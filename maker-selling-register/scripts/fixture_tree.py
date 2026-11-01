import json
import sys
from html.parser import HTMLParser
from typing import Any


class FixtureParser(HTMLParser):
    VOID = set('area base br col embed hr img input link meta param source track wbr'.split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root: dict[str, Any] = {'tag': '#document', 'attrs': {}, 'children': []}
        self.stack: list[dict[str, Any]] = [self.root]

    def handle_starttag(self, tag, attrs):
        node: dict[str, Any] = {'tag': tag, 'attrs': dict(attrs), 'children': []}
        self.stack[-1]['children'].append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index]['tag'] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1]['children'].append({'text': data})


if __name__ == '__main__':
    parser = FixtureParser()
    parser.feed(sys.stdin.buffer.read().decode('utf-8-sig'))
    sys.stdout.buffer.write(json.dumps(parser.root, ensure_ascii=False).encode('utf-8'))
