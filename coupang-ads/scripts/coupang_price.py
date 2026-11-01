# -*- coding: utf-8 -*-
"""쿠팡 판매가 책정 + 손익분기 ROAS + 최대 CPC 계산기.

모든 금액은 원 단위. 입력 금액의 부가세 기준은 인자 설명에 적힌 대로 넣는다.
  - 원가·원가배송비: 실제로 낸 돈(카드 결제액 등)
  - 판매수수료율·입출고비·반품비·광고비: 쿠팡 화면 기준(부가세 별도) → 계산할 때 ×1.1
  - 판매자 부담 택배비: 실제로 낸 돈(부가세 포함)

사용 예:
  python coupang_price.py --cost-cny 25 --fee-rate 0.108 --target-margin 0.15 --cvr 0.03
  python coupang_price.py --price 19900 --cost-krw 5000 --fee-rate 0.108
  python coupang_price.py --batch products.csv --out 결과.xlsx
"""
import argparse, copy, csv, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FEES = os.path.join(os.path.dirname(HERE), 'references', 'fees.json')
PROFILE = r'C:\Users\imda0\.gjc\agent\skills\naver-coupang-register\config\seller_profile.json'
VAT = 1.1


def load_defaults():
    d = {'cny': 200, 'ship': 3500}
    try:
        p = json.load(open(PROFILE, encoding='utf-8'))['pricing']
        d['cny'] = p.get('cnyToKrw', 200)
        d['ship'] = p.get('shippingCostKrw', 3500)
    except Exception:
        pass
    return d


def ceil_to(x, step):
    return int(math.ceil(x / step) * step)


class Item:
    """상품 1개의 비용 구조. net(price, ad_ex) = 개당 순이익(부가세 정산 후)."""

    def __init__(self, a):
        self.a = a
        self.cost = a.cost_krw if a.cost_krw is not None else (a.cost_cny or 0) * a.cny_rate
        self.cost_ship = a.cost_ship
        self.extra = a.extra

    # 판매가와 무관한 고정비 (deductible: 세금계산서로 매입세액 공제 가능, 부가세 포함 금액)
    def fixed(self, price=0):
        a = self.a
        ded, non = 0.0, 0.0
        prod = self.cost + self.cost_ship
        if a.cost_vat_deductible:
            ded += prod
        else:
            non += prod
        non += self.extra
        if a.channel == 'wing':
            ded += a.ship_cost                      # 무료배송 판매자 부담 택배비
            ded += a.return_rate * a.return_loss    # 반품 1건당 손실 × 반품률
        else:  # 로켓그로스
            ded += a.rg_fulfill * VAT
            restock = a.rg_restock if a.rg_restock else restock_fee(price)
            ded += a.return_rate * (a.rg_return_pickup + restock) * VAT
        return ded, non

    def net(self, price, ad_ex):
        """price: 고객 결제 판매가(부가세 포함). ad_ex: 판매 1개당 광고비(쿠팡 화면, 부가세 별도)."""
        a = self.a
        ded, non = self.fixed(price)
        ded += price * a.fee_rate * VAT + ad_ex * VAT
        if a.vat_mode == 'general':
            # 매출세액 price/11 납부, 공제 가능 매입은 /1.1 만큼만 실비
            return price / VAT - ded / VAT - non
        if a.vat_mode == 'simple':
            # 간이과세: 납부세액 = 판매가 × 업종 부가가치율 × 10% − 공제매입 × 0.5%
            tax = max(0.0, price * a.simple_rate * 0.1 - ded * 0.005)
            return price - ded - non - tax
        return price - ded - non  # ignore: 영상 방식(부가세 정산 무시)

    def breakeven_ad(self, price):
        """순이익 0이 되는 판매 1개당 광고비(부가세 별도)."""
        n0 = self.net(price, 0)
        n1 = self.net(price, 1000)
        slope = (n1 - n0) / 1000
        return -n0 / slope

    def solve_price(self, target_margin, ad_share_ex):
        """순이익 = target_margin × 판매가 가 되는 판매가. ad_share_ex = 광고비(부가세 별도)/판매가."""
        f = lambda p: self.net(p, p * ad_share_ex) - target_margin * p
        f0, f1 = f(0), f(100000)
        slope = (f1 - f0) / 100000
        if slope <= 0:
            return None
        return -f0 / slope


def live():
    try:
        return json.load(open(FEES, encoding='utf-8')).get('wing_live_20261022', {})
    except Exception:
        return {}


def restock_fee(price):
    # 로켓그로스 반품 재입고비(프로모션가, 부가세 별도) — 판매가 구간별
    for lim, fee in live().get('rg_restock_promo_vat_excluded', []):
        if lim is None or price < lim:
            return fee
    return 0


def minimum_no_ad_price(item):
    """광고비 0원일 때 손익분기인 최초 100원 단위 판매가.

    로켓그로스 반품 재입고비는 판매가 구간별로 계단식 변동하므로
    전체 범위를 한 번에 이분 탐색하지 않고 각 구간에서 찾는다.
    """
    a = item.a
    limits = []
    if a.channel == 'rg' and not a.rg_restock:
        limits = [int(lim) for lim, _ in live().get('rg_restock_promo_vat_excluded', []) if lim is not None]
    limits = sorted(set(lim for lim in limits if lim > 0))
    start = 0
    for stop in limits + [None]:
        lower = ceil_to(start, 100)
        if stop is None:
            upper = max(100, lower)
            while item.net(upper, 0) < -1e-7 and upper < 10**15:
                upper *= 2
            if item.net(upper, 0) < -1e-7:
                return None
        else:
            upper = ((stop - 1) // 100) * 100
            if upper < lower:
                start = stop
                continue
        if item.net(lower, 0) >= -1e-7:
            return lower
        if item.net(upper, 0) >= -1e-7:
            lo, hi = lower // 100, upper // 100
            while lo + 1 < hi:
                mid = (lo + hi) // 2
                if item.net(mid * 100, 0) >= -1e-7:
                    hi = mid
                else:
                    lo = mid
            return hi * 100
        if stop is not None:
            start = stop
    return None


def apply_live(a):
    """--category / --rg-size 를 윙 안내값으로 채운다. 직접 준 값이 우선."""
    L = live()
    notes = []
    if a.fee_rate is None and a.category:
        r = L.get('commission_rate_vat_excluded', {}).get(a.category)
        if r is None:
            raise SystemExit('카테고리 없음: ' + a.category + ' / 가능: ' + ', '.join(L.get('commission_rate_vat_excluded', {})))
        a.fee_rate = r
        notes.append(f'수수료 {r:.1%}: 윙 수수료 안내 대분류 기본값(말단 카테고리는 등록 화면에서 재확인)')
    if a.channel == 'rg' and a.rg_size and not a.rg_fulfill:
        f = L['rg_min_fee_vat_excluded'][a.rg_size]
        a.rg_fulfill = f['inout'] + f['ship']
        notes.append(f'로켓그로스 {a.rg_size} 입출고 {f["inout"]}+배송 {f["ship"]}원: 윙 안내 최소값(실제는 카테고리·판매가로 더 높을 수 있음)')
    return notes


def apply_biz(a):
    biz = getattr(a, 'biz', None)
    if biz == 'daehaeng':
        if a.channel != 'wing':
            raise SystemExit('구매대행(--biz daehaeng)은 --channel rg를 사용할 수 없습니다.')
        a.cost_vat_deductible = False
        if not getattr(a, 'cvr_explicit', False):
            a.cvr = 0.02
    elif biz == 'saip':
        a.cost_vat_deductible = True
        if not getattr(a, '_biz_applied', False):
            if a.duty_rate < 0:
                raise SystemExit('--duty-rate는 0 이상이어야 합니다.')
            if (a.landed_rate is not None and a.cost_cny is not None
                    and a.cost_krw is None and a.cost_ship is None):
                if a.landed_rate <= 0:
                    raise SystemExit('--landed-rate는 0보다 커야 합니다.')
                a.cost_krw = a.cost_cny * a.landed_rate
                a._landed_estimate = f'위안×{a.landed_rate:g} (배송·관부가세 포함)'
                a.cost_ship = 0
                a._duty = a._import_vat = a._original_cost_ship = 0
                a._biz_applied = True
                return []
            cost = a.cost_krw if a.cost_krw is not None else (a.cost_cny or 0) * a.cny_rate
            original_ship = a.cost_ship or 0
            duty = (cost + original_ship) * a.duty_rate
            if a.import_vat_base == 'auto':
                vat_base = cost + original_ship + duty
            else:
                try:
                    vat_base = float(a.import_vat_base)
                except (TypeError, ValueError):
                    raise SystemExit('--import-vat-base는 auto 또는 원화 과세표준 숫자여야 합니다.')
                if vat_base < 0:
                    raise SystemExit('--import-vat-base는 0 이상이어야 합니다.')
            a.cost_ship = original_ship + duty
            a._duty = duty
            a._import_vat = vat_base * 0.1
            a._original_cost_ship = original_ship
            a._biz_applied = True
    return []


def analyze(a):
    if a.coupon_krw < 0:
        raise SystemExit('--coupon-krw는 0 이상이어야 합니다.')
    if a.coupang_min_roas <= 0:
        raise SystemExit('--coupang-min-roas는 0보다 커야 합니다.')
    notes = apply_biz(a) + apply_live(a)
    if a.cost_ship is None:
        a.cost_ship = 0
    if a.fee_rate is None:
        return {'오류': '--fee-rate 또는 --category 필요'}
    it = Item(a)
    out = {'입력': {
        '판매방식': '로켓그로스' if a.channel == 'rg' else '윙 판매자배송',
        '원가(원)': round(it.cost), '원가배송비': a.cost_ship, '기타비용': a.extra,
        '판매수수료율(부가세별도)': a.fee_rate, '부가세방식': a.vat_mode,
        '목표순이익률': a.target_margin, '예상전환율': a.cvr,
    }}
    if getattr(a, 'biz', None):
        out['입력']['사업방식'] = '구매대행' if a.biz == 'daehaeng' else '사입'
    if getattr(a, 'biz', None) == 'daehaeng':
        out['메모'] = '구매대행 부가세는 판매액 전체 과세로 보수 계산(신고 방식에 따라 수수료분만 과세 가능, 세무사 확인)'
    elif getattr(a, 'biz', None) == 'saip':
        out['비용내역'] = {
            '원래 원가배송비': a._original_cost_ship,
            '관세(개당)': round(a._duty, 2),
            '관세 포함 원가배송비': round(a.cost_ship, 2),
            '수입부가세(공제 대상, 현금 선지출)': round(a._import_vat, 2),
            '수입부가세 최종 실비': 0,
        }
        if getattr(a, '_landed_estimate', None):
            out['비용내역']['원가 어림셈'] = a._landed_estimate
    if notes:
        out['값 출처'] = notes
    # 1) 광고비 비중: 목표 ROAS(쿠팡 화면)를 주면 그대로, 아니면 광고 매출 비중 × 1/ROAS
    if a.price is None:
        if a.target_roas:
            ad_share = a.ad_sales_ratio / a.target_roas
            p = it.solve_price(a.target_margin, ad_share)
            basis = f'모든 판매의 {a.ad_sales_ratio:.0%}가 광고 주문이고 쿠팡 화면 ROAS {a.target_roas:.0%}에서 순이익 {a.target_margin:.0%}'
        else:
            p = it.solve_price(a.target_margin, 0)
            basis = f'광고 없이 순이익 {a.target_margin:.0%}'
        if p is None:
            out['오류'] = '수수료·광고 비중이 너무 커서 어떤 가격으로도 목표 이익이 안 나옵니다.'
            return out
        price = ceil_to(p, a.round_to)
    else:
        price = a.price
        p, basis = price, '사용자가 지정한 고객 결제가'
    registered = int(price + a.coupon_krw)
    out['권장판매가'] = {
        '계산값': round(p), '최종판매가': price,
        '등록 판매가(쿠폰 전)': registered,
        '정상가(20%할인표시)': ceil_to(registered / 0.8, 100), '근거': basis,
    }
    # 2) 지표
    n0 = it.net(price, 0)
    be_ad = it.breakeven_ad(price)
    res = {'판매가': price, '광고전 개당순이익': round(n0), '광고전 순이익률': round(n0 / price, 4)}
    floor = minimum_no_ad_price(it)
    res['최저 허용 판매가(광고 없이 순이익 0)'] = floor if floor is not None else '불가'
    res['최대 허용 할인율(등록 판매가 대비, 손익분기까지)'] = (
        f'{(1 - floor / registered):.2%}' if floor is not None and registered > 0 else '불가'
    )
    if be_ad > 0:
        be_roas = price / be_ad
        res['손익분기 광고비(개당,부가세별도)'] = round(be_ad)
        res['손익분기 ROAS(쿠팡화면)'] = f'{be_roas:.0%}'
        # 목표 순이익을 남기는 광고비
        tgt_ad = be_ad * (1 - (a.target_margin * price) / n0) if n0 > 0 else 0
        # tgt_ad = 판매 1개 평균으로 쓸 수 있는 광고비. 광고 주문 1건당으로는 tgt_ad / 광고 주문 비중
        r = a.ad_sales_ratio
        if tgt_ad > 0:
            res[f'목표 ROAS(광고주문 {r:.0%} 기준,순이익 {a.target_margin:.0%},쿠팡화면)'] = f'{price * r / tgt_ad:.0%}'
            res[f'목표 ROAS(모든 주문이 광고일 때,쿠팡화면)'] = f'{price / tgt_ad:.0%}'
        else:
            res[f'목표 ROAS(순이익 {a.target_margin:.0%} 유지,쿠팡화면)'] = '불가(광고 없이도 목표 미달)'
        res['학습 단계 목표ROAS(첫 1~2주)'] = f'{ceil_to(max(be_roas * 1.1, a.coupang_min_roas) * 100, 50)}%'
        res['수익 단계 목표ROAS(주간 점검부터)'] = f'{ceil_to(max(be_roas * 1.5, price * r / tgt_ad if tgt_ad > 0 else be_roas * 1.5) * 100, 50)}%'
        if be_roas > a.coupang_min_roas:
            caution = '학습 단계도 적자 가능: 학습 예산 총액(일예산×7) 승인 필요'
            out['메모'] = out.get('메모', '') + (' / ' if out.get('메모') else '') + caution
        if a.cvr:
            mx = be_ad * a.cvr
            res['최대 허용 CPC(손익분기,부가세별도)'] = round(mx)
            if tgt_ad > 0:
                res[f'목표이익 유지 CPC(광고주문 {r:.0%} 기준)'] = round(tgt_ad / r * a.cvr)
            res['판정'] = ('광고 가능' if mx >= a.min_bid * 1.5 else
                         '빠듯함: 롱테일 최소입찰만' if mx >= a.min_bid else
                         '광고 비추천: 최대 CPC가 최소 입찰가보다 낮음')
    else:
        res['판정'] = '광고 없이도 적자 — 가격 또는 원가 재검토'
    # 총 비용률(D11-9): 수수료 + 물류·택배 + 광고(부가세 포함 실지출, 판매가 대비)
    fee_cost = price * a.fee_rate * VAT
    if a.channel == 'wing':
        logi_cost = a.ship_cost
        logi_label = '판매자 부담 택배비'
    else:
        logi_cost = a.rg_fulfill * VAT
        logi_label = '로켓그로스 입출고+배송비'
    if a.target_roas:
        ad_cost = price * a.ad_sales_ratio / a.target_roas * VAT
        ad_label = f'광고(목표 ROAS {a.target_roas:.0%}·광고주문 {a.ad_sales_ratio:.0%} 반영 개당 평균)'
    else:
        ad_cost = 0.0
        ad_label = '광고 0원(--target-roas 미지정)'
    total_ratio = (fee_cost + logi_cost + ad_cost) / price if price else 0
    res['총 비용률(수수료+물류·택배+광고, 판매가 대비)'] = f'{total_ratio:.1%}'
    res['총 비용률 내역(부가세 포함, 원)'] = (
        f'수수료 {fee_cost:,.0f} + {logi_label} {logi_cost:,.0f} + {ad_label} {ad_cost:,.0f}'
        f' = {fee_cost + logi_cost + ad_cost:,.0f}')
    warns = []
    if total_ratio > 0.40:
        warns.append('총 비용률 40% 초과 경고')
    if price < 10000:
        warns.append('판매가 1만 원 미만: 광고·물류비 구조상 불리(스월백 7개 영상)')
    if price < 3000:
        warns.append('쿠팡 최소 판매가 정책 확인 필요')
    for w in warns:
        out['메모'] = out.get('메모', '') + (' / ' if out.get('메모') else '') + w
    if a.market_price:
        res['경쟁가 대비'] = f'{price / a.market_price - 1:+.0%} (경쟁 {a.market_price:,}원)'
    out['결과'] = res
    return out


class ExplicitCvr(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        namespace.cvr_explicit = True


def parser():
    d = load_defaults()
    ap = argparse.ArgumentParser(description='쿠팡 판매가·손익분기 ROAS·최대 CPC 계산기')
    ap.add_argument('--channel', choices=['wing', 'rg'], default='wing', help='wing=판매자배송, rg=로켓그로스')
    ap.add_argument('--biz', choices=['daehaeng', 'saip'], help='구매대행 / 사입. 생략 시 기존 계산 유지')
    ap.add_argument('--duty-rate', type=float, default=0.08, help='[사입] 개당 과세가격의 관세율(기본 8%%)')
    ap.add_argument('--landed-rate', type=float, help='[사입] 원가배송비 미지정 시 위안당 실매입가(배송·관부가세 포함 어림값)')
    ap.add_argument('--import-vat-base', default='auto', help='[사입] 수입부가세 과세표준(원) 또는 auto')
    ap.add_argument('--compare', action='store_true', help='구매대행/사입-윙/사입-로켓그로스 세 방식 비교')
    ap.add_argument('--price', type=int, help='판매가를 정해 두고 지표만 볼 때(부가세 포함)')
    ap.add_argument('--cost-krw', type=float, help='개당 원가(원, 실제 결제액)')
    ap.add_argument('--cost-cny', type=float, help='개당 원가(위안)')
    ap.add_argument('--cny-rate', type=float, default=d['cny'], help='위안 환율(카드 수수료 포함 실환율 권장)')
    ap.add_argument('--cost-ship', type=float, default=None, help='개당 원가배송비(해외배송·배대지·관부가세, 원; 미지정과 0 구별)')
    ap.add_argument('--extra', type=float, default=0, help='개당 기타비용(포장재·사은품 등, 원)')
    ap.add_argument('--cost-vat-deductible', action='store_true', help='원가에 매입세액공제 가능(사입 수입부가세·세금계산서)')
    ap.add_argument('--category', help='대분류(예 주방용품): 윙 수수료 안내값 자동 적용')
    ap.add_argument('--rg-size', choices=['극소형', '소형', '중형', '대형1', '대형2', '특대형'], help='[rg] 사이즈: 윙 안내 최소 입출고+배송비 자동 적용')
    ap.add_argument('--fee-rate', type=float, required=False, help='쿠팡 카테고리 판매수수료율(부가세 별도, 예 0.108)')
    ap.add_argument('--ship-cost', type=float, default=d['ship'], help='[wing] 무료배송 시 판매자 부담 택배비(원)')
    ap.add_argument('--return-rate', type=float, default=0.03, help='반품률')
    ap.add_argument('--return-loss', type=float, default=0, help='[wing] 반품 1건당 판매자 손실(원)')
    ap.add_argument('--rg-fulfill', type=float, default=0, help='[rg] 입출고+배송비(부가세 별도, 원)')
    ap.add_argument('--rg-return-pickup', type=float, default=0, help='[rg] 반품회수비(부가세 별도)')
    ap.add_argument('--rg-restock', type=float, default=0, help='[rg] 반품재입고비(부가세 별도)')
    ap.add_argument('--vat-mode', choices=['general', 'simple', 'ignore'], default='general',
                    help='general=일반과세(기본), simple=간이과세, ignore=영상 방식')
    ap.add_argument('--simple-rate', type=float, default=0.15, help='간이과세 업종 부가가치율(소매 15%%)')
    ap.add_argument('--target-margin', type=float, default=0.15, help='목표 순이익률(판매가 대비)')
    ap.add_argument('--target-roas', type=float, help='판매가 산정에 쓸 쿠팡 화면 ROAS(예 5 = 500%%)')
    ap.add_argument('--coupang-min-roas', type=float, default=3.55, help='학습 단계 쿠팡 추천 최소 ROAS(기본 3.55 = 355%%)')
    ap.add_argument('--coupon-krw', type=float, default=0, help='즉시할인·다운로드 쿠폰 합계(원, 기본 0)')
    ap.add_argument('--ad-sales-ratio', type=float, default=0.5, help='전체 판매 중 광고 주문 비중(기본 0.5)')
    ap.add_argument('--cvr', type=float, default=0.03, action=ExplicitCvr, help='예상 전환율(클릭→주문)')
    ap.add_argument('--min-bid', type=float, default=100, help='쿠팡 최소 입찰가')
    ap.add_argument('--round-to', type=int, default=100)
    ap.add_argument('--market-price', type=int, help='경쟁 상품 판매가(비교용)')
    ap.add_argument('--fees-json', default=FEES)
    ap.add_argument('--batch', help='CSV 일괄 계산(열 이름=인자 이름, 예 name,cost_cny,fee_rate)')
    ap.add_argument('--out', help='--batch 또는 --compare 결과 xlsx 경로')
    ap.add_argument('--json', action='store_true')
    return ap


def show(r):
    for k, v in r.items():
        if isinstance(v, dict):
            print(f'[{k}]')
            for kk, vv in v.items():
                print(f'  {kk}: {vv:,}' if isinstance(vv, (int,)) and not isinstance(vv, bool) else f'  {kk}: {vv}')
        else:
            print(f'{k}: {v}')


def run_compare(a):
    columns = ('방식', '판매가', '등록 판매가(쿠폰 전)', '정상가', '개당순이익',
               '최저 허용 판매가', '최대 허용 할인율', '손익분기ROAS',
               '학습 단계 목표ROAS', '수익 단계 목표ROAS', '최대CPC', '총 비용률', '판정')
    scenarios = (
        ('구매대행(wing)', 'daehaeng', 'wing'),
        ('사입-판매자배송(wing)', 'saip', 'wing'),
        ('사입-로켓그로스(rg)', 'saip', 'rg'),
    )
    rows = []
    for name, biz, channel in scenarios:
        s = copy.copy(a)
        s.biz, s.channel = biz, channel
        if channel == 'rg':
            s.rg_size = s.rg_size or '소형'
        r = analyze(s)
        if '오류' in r:
            raise SystemExit(f'{name}: {r["오류"]}')
        price = r['결과']['판매가']
        ad_cost = price * s.ad_sales_ratio / s.target_roas if s.target_roas else 0
        res = r['결과']
        rows.append({
            '방식': name, '판매가': price,
            '등록 판매가(쿠폰 전)': r['권장판매가']['등록 판매가(쿠폰 전)'],
            '정상가': r['권장판매가']['정상가(20%할인표시)'],
            '개당순이익': round(Item(s).net(price, ad_cost)),
            '최저 허용 판매가': res['최저 허용 판매가(광고 없이 순이익 0)'],
            '최대 허용 할인율': res['최대 허용 할인율(등록 판매가 대비, 손익분기까지)'],
            '손익분기ROAS': res.get('손익분기 ROAS(쿠팡화면)', '불가'),
            '학습 단계 목표ROAS': res.get('학습 단계 목표ROAS(첫 1~2주)', '불가'),
            '수익 단계 목표ROAS': res.get('수익 단계 목표ROAS(주간 점검부터)', '불가'),
            '최대CPC': res.get('최대 허용 CPC(손익분기,부가세별도)', '불가'),
            '총 비용률': res.get('총 비용률(수수료+물류·택배+광고, 판매가 대비)', '미확인'),
            '판정': res.get('판정', '미확인'),
        })
    if a.out:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '방식비교'
        ws.append(columns)
        for row in rows:
            ws.append([row[c] for c in columns])
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill('solid', fgColor='DDEBF7')
            cell.alignment = Alignment(horizontal='center')
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(40, max(12, max(len(str(c.value)) for c in col) * 1.8))
        ws.freeze_panes = 'B2'
        wb.save(a.out)
        print('저장:', a.out, len(rows), '행 / 시트: 방식비교')
    elif a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print('개당순이익: 목표 ROAS와 광고주문 비중 반영(목표 ROAS 생략 시 광고비 0원)')
        print('| ' + ' | '.join(columns) + ' |')
        print('|' + '|'.join('---' for _ in columns) + '|')
        for row in rows:
            print('| ' + ' | '.join(f'{row[c]:,}' if type(row[c]) is int else str(row[c]) for c in columns) + ' |')


def run_batch(ap, a):
    rows = list(csv.DictReader(open(a.batch, encoding='utf-8-sig')))
    flat = []
    for row in rows:
        argv = []
        for k, v in row.items():
            if k == 'name' or v in (None, ''):
                continue
            key = '--' + k.replace('_', '-')
            if key in ('--cost-vat-deductible',):
                if v.strip().lower() in ('1', 'y', 'yes', 'true', 'o'):
                    argv.append(key)
                continue
            argv += [key, v]
        ra = ap.parse_args(argv)
        r = analyze(ra)
        f = {'상품': row.get('name', '')}
        for sec in ('입력', '권장판매가', '결과'):
            for k, v in r.get(sec, {}).items():
                f[k] = v
        if '오류' in r:
            f['오류'] = r['오류']
        flat.append(f)
    if a.out:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = '판매가 책정'
        cols = []
        for f in flat:
            for k in f:
                if k not in cols:
                    cols.append(k)
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='DDEBF7')
        for f in flat:
            ws.append([f.get(c, '') for c in cols])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(10, min(40, max(len(str(c.value)) for c in col) * 1.6))
        ws.freeze_panes = 'B2'
        wb.save(a.out)
        print('저장:', a.out, len(flat), '행')
    else:
        print(json.dumps(flat, ensure_ascii=False, indent=1))


def main():
    ap = parser()
    a = ap.parse_args()
    if a.batch:
        return run_batch(ap, a)
    if a.fee_rate is None and not a.category:
        ap.error('--fee-rate 필요(카테고리 판매수수료율, references/fees.json 참고)')
    if a.price is None and a.cost_krw is None and a.cost_cny is None:
        ap.error('--price 또는 --cost-krw/--cost-cny 중 하나 필요')
    if a.compare:
        return run_compare(a)
    r = analyze(a)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r)


if __name__ == '__main__':
    main()
