/**
 * Ego entry point for the existing Wing form filler.
 * Run from an ego-browser nodejs script with a Page from the caller's TaskSpace.
 * Never calls the final product registration button.
 */
import legacy from './fill_wing.js';
import adapter from './ego_page_adapter.js';

export async function fillWingEgo({ page, spec, save = false }) {
  if (!page || !spec?.wing) throw new Error('Ego Page and spec.wing are required');
  return legacy.fillWing({ page: adapter.egoPageAdapter(page), spec, save });
}

export async function openWingForm(page) {
  await page.goto('https://wing.coupang.com/tenants/seller-web/vendor-inventory/formV2', {
    waitUntil: 'commit',
    timeout: 60_000
  });
  return page;
}
