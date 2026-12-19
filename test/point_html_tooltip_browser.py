"""Offline browser acceptance runner for mpld3 PR #557.
Run from a checkout: python /path/to/mpld3_tooltip_browser_acceptance.py --repo .
Requires the checked-out mpld3 dependencies and Playwright + Chromium.
No remote navigation: window.open is recorded instead of opening a website.
"""
import argparse
import sys
import tempfile
from pathlib import Path


def exercise(page, path, element_id, labels, expected, *, require_d3=True, resources=None):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    # Inline local libraries before rendering; no external requests allowed.
    import re
    html = path.read_text(encoding='utf-8')
    for name, resource in (resources or {}).items():
        url = 'http://tooltip.test/' + name
        pattern = r'<script\b[^>]*\bsrc="' + re.escape(url) + r'"[^>]*>\s*</script>'
        js = resource.read_text(encoding='utf-8')
        js = re.sub(r'</script', lambda m: '<\\/' + m.group(0)[2:], js, flags=re.I)
        html, count = re.subn(pattern, lambda _: '<script>' + js + '</script>', html)
        assert count == 1, (name, count)
    init = '<script>window.__opened = []; window.open = (url, target) => { window.__opened.push([url, target]); return null; };</script>'
    # Insert before the first script, not before the doctype (quirks mode).
    match = re.search(r'<script\b', html, flags=re.I)
    assert match is not None, 'No script element in generated figure'
    html = html[:match.start()] + init + html[match.start():]
    page.route('**/*', lambda route: route.abort())
    page.set_default_timeout(10000)
    page.set_content(html, wait_until='load')
    page.wait_for_function('id => typeof mpld3 !== "undefined" && !!mpld3.get_element(id)', arg=element_id)
    if require_d3:
        assert page.evaluate('document.compatMode') == 'CSS1Compat'
        version = page.evaluate('d3.version')
        assert version.startswith('5.'), f'Expected D3 v5, got {version}'
    count = page.evaluate('id => { const nodes = mpld3.get_element(id).elements().nodes(); nodes.forEach((n,i)=>n.setAttribute("data-tooltip-test", i)); return nodes.length; }', element_id)
    assert count == len(labels), (count, len(labels))
    tooltip = page.locator('.mpld3-tooltip')
    assert tooltip.count() == 1
    for i, label in enumerate(labels):
        point = page.locator(f'[data-tooltip-test="{i}"]')
        assert tooltip.evaluate('e => getComputedStyle(e).visibility') == 'hidden'
        point.dispatch_event('mouseover', {'bubbles': True, 'clientX': 40, 'clientY': 50})
        assert tooltip.inner_html() == label, (i, tooltip.inner_html(), label)
        assert tooltip.evaluate('e => getComputedStyle(e).visibility') == 'visible'
        point.dispatch_event('mousemove', {'bubbles': True, 'clientX': 40, 'clientY': 50})
        assert tooltip.evaluate('e => [e.style.left, e.style.top]') == ['44px', '58px']
        page.evaluate('window.__opened.length = 0')
        point.dispatch_event('mousedown', {'bubbles': True, 'button': 0, 'clientX': 40, 'clientY': 50})
        actual = page.evaluate('window.__opened')
        want = [[expected[i], '_blank']] if expected[i] is not None else []
        assert actual == want, (i, actual, want)
        point.dispatch_event('mouseout', {'bubbles': True})
        assert tooltip.evaluate('e => getComputedStyle(e).visibility') == 'hidden'
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--chromium', help='Optional path to system Chromium executable')
    args = parser.parse_args()
    repo = args.repo.resolve()
    if not (repo / 'mpld3' / 'plugins.py').is_file():
        parser.error(f'Not a mpld3 checkout: {repo}')
    sys.path.insert(0, str(repo))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import mpld3
    from mpld3 import plugins, urls
    from playwright.sync_api import sync_playwright
    assert repo in Path(mpld3.__file__).resolve().parents, mpld3.__file__
    d3 = Path(urls.D3_LOCAL).resolve()
    library = Path(urls.MPLD3_LOCAL).resolve()
    assert d3.is_file() and library.is_file(), (d3, library)
    labels = ['<b>first</b>', '<i>second</i>', '<span>third</span>']
    a, b = 'https://example.com/first', 'https://example.com/third'
    cases = [('omitted', None, [None]*3), ('none', None, [None]*3),
             ('empty', [], [None]*3), ('short', [a], [a, None, None]),
             ('mixed', [a, None, b], [a, None, b])]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(**({'executable_path': args.chromium} if args.chromium else {}))
        passed = 0
        try:
            for kind in ['line', 'scatter']:
                for case, targets, expected in cases:
                    fig, ax = plt.subplots()
                    try:
                        points = ax.plot([0,1,2], [1,0,2], 'o')[0] if kind == 'line' else ax.scatter([0,1,2], [1,0,2])
                        kw = {} if case == 'omitted' else {'targets': targets}
                        plugin = plugins.PointHTMLTooltip(points, labels, hoffset=4, voffset=8, **kw)
                        plugins.connect(fig, plugin)
                        html = mpld3.fig_to_html(fig, d3_url='http://tooltip.test/d3.js', mpld3_url='http://tooltip.test/mpld3.js', template_type='simple')
                        path = Path(tmp) / f'{kind}-{case}.html'
                        path.write_text('<!doctype html><meta charset="utf-8">'+html, encoding='utf-8')
                    finally:
                        plt.close(fig)
                    page = browser.new_page()
                    try:
                        exercise(page, path, plugin.get_dict()['id'], labels, expected, resources={'d3.js': d3, 'mpld3.js': library})
                        print(f'PASS {kind}/{case}', flush=True)
                        passed += 1
                    finally:
                        page.close()
        finally:
            browser.close()
    print(f'{passed}/{2*len(cases)} browser cases passed')


if __name__ == '__main__':
    main()
