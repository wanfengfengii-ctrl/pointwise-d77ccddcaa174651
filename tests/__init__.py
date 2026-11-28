from contextlib import closing
from dataclasses import dataclass, field
from functools import partial
from html.parser import HTMLParser
from http.cookiejar import CookieJar
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

from desk.runtime import connect_database, initialize_database
from desk.server import make_server


SAMPLES = Path(__file__).resolve().parents[1] / 'samples'
LEFT = ['1,1', '1,2']
RIGHT = ['1,3', '1,4']
FULL = ['1,1', '1,2', '1,3', '1,4']


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    children: list['Element'] = field(default_factory=list)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class Markup(HTMLParser):
    _VOID = {'meta', 'input', 'link', 'br', 'hr'}

    def __init__(self, status: int, source: str):
        super().__init__()
        self.status = status
        self.source = source
        self.root = Element('document', {})
        self.stack = [self.root]
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        element = Element(tag, {name: value or '' for name, value in attrs})
        self.stack[-1].children.append(element)
        if tag not in self._VOID:
            self.stack.append(element)

    def handle_endtag(self, tag):
        if self.stack[-1].tag != tag:
            raise AssertionError(f'Unexpected end tag {tag} after {self.stack[-1].tag}')
        self.stack.pop()

    def one(self, identifier: str) -> Element:
        matches = [node for node in self.root.walk() if node.attrs.get('id') == identifier]
        if len(matches) != 1:
            raise AssertionError(f'Expected one element with id {identifier!r}, got {len(matches)}')
        return matches[0]

    def values(self, attribute: str, identifier: str | None = None) -> list[str]:
        base = self.root if identifier is None else self.one(identifier)
        return [node.attrs[attribute] for node in base.walk() if attribute in node.attrs]

    def form(self, identifier: str) -> tuple[str, dict[str, str]]:
        form = self.one(identifier)
        if form.tag != 'form' or form.attrs['method'] != 'post':
            raise AssertionError(f'Expected a POST form for {identifier!r}')
        fields = {node.attrs['name']: node.attrs['value'] for node in form.walk()
                  if node.tag == 'input' and node.attrs.get('type') == 'hidden'}
        return form.attrs['action'], fields

    def proof_colours(self) -> list[list[str]]:
        return [[node.attrs['data-cell'], node.attrs['data-colour']]
                for node in self.one('proof-colours').walk() if 'data-cell' in node.attrs]


class Browser:
    def __init__(self, address):
        host, port = address
        self.base = f'http://{host}:{port}'
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def request(self, path: str, data: dict | None = None) -> Markup:
        status, body, _content_type = self.raw(path, data)
        return Markup(status, body)

    def raw(self, path: str, data: dict | None = None) -> tuple[int, str, str]:
        payload = None if data is None else urlencode(data).encode('ascii')
        request = Request(self.base + path, data=payload)
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return (response.code, response.read().decode('utf-8'),
                    response.headers.get_content_type())

    def document(self, path: str, data: dict | None = None) -> tuple[int, dict]:
        status, body, content_type = self.raw(path, data)
        if content_type != 'application/json':
            raise AssertionError(f'Expected JSON from {path}, got {content_type}: {body[:200]}')
        return status, json.loads(body)

    def json_post(self, path: str, document: object) -> tuple[int, str]:
        status, body, _content_type = self.raw(path, {'document': json.dumps(document)})
        return status, body

    def workspace(self, paper='P') -> Markup:
        return self.request('/workspace?' + urlencode({'paper': paper}))

    def guide(self, first='1,2', second='1,3', action='add', paper='P') -> Markup:
        return self.request('/guides', dict(paper=paper, first=first, second=second, action=action))

    def preview(self, start='1,1', colour='blue', paper='P') -> Markup:
        return self.request('/previews', dict(paper=paper, start=start, colour=colour))

    def confirm(self, preview: Markup) -> Markup:
        action, data = preview.form('confirm')
        return self.request(action, data)

    def sample(self, sample_id: str) -> Markup:
        return self.request('/samples?' + urlencode({'sample': sample_id}))

    def issue(self, paper='P') -> Markup:
        return self.request('/proofs', {'paper': paper})

    def proof(self, proof_id: str) -> Markup:
        return self.request('/proofs?' + urlencode({'proof': proof_id}))


class WorkshopTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='rubbing-workshop-'))
        self.db_path = Path(directory) / 'workshop.sqlite3'
        self.server = None
        self.addCleanup(self.stop)
        self.boot()

    def database(self):
        return closing(connect_database(self.db_path))

    def boot(self):
        self.stop()
        with self.database() as database:
            initialize_database(database)
        self.server = make_server(partial(connect_database, self.db_path), port=0)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()
        self.browser = self.peer()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def peer(self) -> Browser:
        return Browser(self.server.server_address)

    def register(self, paper='P', rows=1, columns=4, paintable=None) -> Markup:
        if paintable is None:
            paintable = [(row, column) for row in range(1, rows + 1)
                         for column in range(1, columns + 1)]
        cells = ';'.join(f'{row},{column}' for row, column in paintable)
        return self.browser.request('/papers', dict(paper=paper, rows=rows, columns=columns, paintable=cells))

    def register_fixture(self, filename: str) -> dict:
        data = json.loads((SAMPLES / filename).read_text(encoding='utf-8'))
        response = self.register(data['paper'], data['rows'], data['columns'], data['paintable'])
        self.assertEqual(response.status, 201, response.source)
        for first, second in data['guides']:
            response = self.browser.guide(f'{first[0]},{first[1]}', f'{second[0]},{second[1]}',
                                          paper=data['paper'])
            self.assertEqual(response.status, 200, response.source)
        return data

    def complete_sample(self, start='1,1', colour='blue', paper='P') -> Markup:
        preview = self.browser.preview(start, colour, paper)
        self.assertEqual(preview.status, 200, preview.source)
        response = self.browser.confirm(preview)
        self.assertEqual(response.status, 201, response.source)
        return response

    def close_paper(self, paper='P'):
        from desk.runtime import main
        self.assertEqual(main(['--db', str(self.db_path), 'close', paper]), 0)
