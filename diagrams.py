"""Fill in SVG fragments omitted by the nLab HTML export."""

import html
import re
from xml.etree import ElementTree

from serve import local_body, raw_page


INCLUDE = re.compile(r"""(<annotation-xml encoding=["']SVG1\.1["']>)\s*"""
                     r"""\[\[!include ([^\]\r\n]+)\]\]\s*(</annotation-xml>)""")

# Some diagrams reference markers defined in a sibling diagram on the same
# original page. Standalone copies of those diagrams omit the definitions.
MARKERS = {
    "svg295arrowhead": "oriental > Delta2",
    "svg296arrowhead": "oriental > Delta2",
    "svg195arrowhead": "adjunction > zigzageta",
}


def expand_diagrams(content, catalog):
    def diagram(title):
        page_id = catalog.resolve(title)
        if not page_id:
            return ""
        body = local_body(raw_page(page_id)).strip()
        if not body.startswith("<svg "):
            return ""
        try:
            root = ElementTree.fromstring(body)
        except ElementTree.ParseError:
            return ""
        return body if root.tag == "{http://www.w3.org/2000/svg}svg" else ""

    def include(match):
        svg = diagram(html.unescape(match[2]))
        return match[1] + svg + match[3] if svg else match[0]

    if "[[!include" in content:
        content = INCLUDE.sub(include, content)
    if "arrowhead)" in content:
        for marker, title in MARKERS.items():
            if f"url(#{marker})" not in content or re.search(rf"""id=["']{marker}["']""", content):
                continue
            definition = re.search(rf"""<marker\b[^>]*\bid=["']{marker}["'].*?</marker>""",
                                   diagram(title), re.S)
            if definition:
                content = re.sub(r"<svg\b[^>]*>", lambda m: m[0] + f"<defs>{definition[0]}</defs>",
                                 content, count=1)
    return content
