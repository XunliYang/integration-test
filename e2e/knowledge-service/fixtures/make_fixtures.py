#!/usr/bin/env python3
"""Generate the fixture set for the knowledge-service suite.

Every fixture is written from scratch with the standard library only, so the
fixtures are reproducible on any host and never carry binary blobs in git:

    * text formats      -- sentinel.md, plain.txt, page.html, table.csv
    * binary formats    -- report.docx (merged-cell table), table.xlsx,
                           slides.pptx, manual.pdf, large.docx

Run it once after checkout:  python3 fixtures/make_fixtures.py
"""
from __future__ import annotations

import hashlib
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))

SENTINEL = '测试环境的归档周期为 30 天'
SENTINEL_ZH_LINES = [
    '# 测试知识库哨兵文档',
    '',
    '本文档只服务于知识服务集成测试，正文包含一句哨兵句，用于判定检索是否命中：',
    '',
    SENTINEL + '。',
    '',
    '## 归档约定',
    '',
    '- 归档窗口：每日 02:00 至 04:00。',
    '- 保留策略：热数据 90 天，冷数据 1 年。',
    '- 归档任务失败时保留原文件，不做删除。',
]


def write_text(name: str, lines: list[str]) -> str:
    path = os.path.join(HERE, name)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    return path


# ----------------------------------------------------------------------
# OOXML helpers
# ----------------------------------------------------------------------

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '{overrides}</Types>'
)


def _rel(rid: str, rtype: str, target: str) -> str:
    return (f'<Relationship Id="{rid}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{rtype}" '
            f'Target="{target}"/>')


def _rels(*rels: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + ''.join(rels) + '</Relationships>')


def _package(path: str, parts: dict[str, str]) -> str:
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, payload in parts.items():
            archive.writestr(name, payload.encode('utf-8'))
    return path


W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _paragraph(text: str) -> str:
    return f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def _cell(text: str, *, span: int = 0, vmerge: str = '') -> str:
    props = ''
    if span:
        props += f'<w:gridSpan w:val="{span}"/>'
    if vmerge:
        props += f'<w:vMerge w:val="{vmerge}"/>' if vmerge != 'continue' else '<w:vMerge/>'
    props = f'<w:tcPr>{props}</w:tcPr>' if props else ''
    body = _paragraph(text) if text else '<w:p/>'
    return f'<w:tc>{props}{body}</w:tc>'


def build_docx(path: str, title: str, paragraphs: list[str],
               table_rows: list[list[str]] | None = None, *, merged: bool = False) -> str:
    """One document with a title, body paragraphs and an optional table.

    ``merged=True`` builds the table that exercises the parser's merged-cell
    path: a two-column header span plus a vertically merged first column.
    """
    body = _paragraph(title) + ''.join(_paragraph(line) for line in paragraphs)
    if table_rows or merged:
        grid = '<w:tblGrid><w:gridCol w:w="4680"/><w:gridCol w:w="4680"/></w:tblGrid>'
        if merged:
            table_rows_xml = (
                '<w:tr>' + _cell(title + '（合并表头）', span=2) + '</w:tr>'
                + '<w:tr>' + _cell('归档对象', vmerge='restart') + _cell('保留策略') + '</w:tr>'
                + '<w:tr>' + _cell('', vmerge='continue') + _cell('热数据 90 天') + '</w:tr>'
                + '<w:tr>' + _cell('', vmerge='continue') + _cell('冷数据 1 年') + '</w:tr>'
            )
        else:
            table_rows_xml = ''.join(
                '<w:tr>' + ''.join(_cell(value) for value in row) + '</w:tr>'
                for row in (table_rows or []))
        body += (f'<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/></w:tblPr>{grid}'
                 f'{table_rows_xml}</w:tbl>')
    body += _paragraph('归档任务失败时保留原文件，不做删除。')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<w:document {W_NS}><w:body>{body}'
                f'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    parts = {
        '[Content_Types].xml': CONTENT_TYPES.format(overrides=(
            '<Override PartName="/word/document.xml" ContentType="application/vnd'
            '.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>')),
        '_rels/.rels': _rels(_rel('rId1', 'officeDocument', 'word/document.xml')),
        'word/document.xml': document,
    }
    return _package(path, parts)


def build_large_docx(path: str, *, target_bytes: int = 300 * 1024) -> str:
    """Pad a document until its deflated size reaches the target.

    The filler is high-entropy but deterministic (SHA-256 of the paragraph
    index, no clock, no randomness), so the fixture stays byte-identical on
    every host while still resisting compression to the target size.
    """
    paragraphs = [f'第 {index} 段：归档窗口为每日 02:00 至 04:00，{SENTINEL}。'
                  for index in range(1, 121)]
    round_index = 0
    while round_index < 200:
        build_docx(path, '归档策略长文', paragraphs)
        if os.path.getsize(path) >= target_bytes:
            return path
        round_index += 1
        paragraphs.extend(
            '填充段 %d-%d：%s' % (round_index, index,
                                hashlib.sha256(f'{round_index}-{index}'.encode()).hexdigest() * 2)
            for index in range(1, 201))
    return path


def build_xlsx(path: str, rows: list[list[str]]) -> str:
    sheet_rows = []
    for index, row in enumerate(rows, start=1):
        cells = ''.join(
            f'<c r="{chr(65 + column)}{index}" t="inlineStr"><is><t xml:space="preserve">{value}'
            f'</t></is></c>' for column, value in enumerate(row))
        sheet_rows.append(f'<row r="{index}">{cells}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>')
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="归档策略" sheetId="1" r:id="rId1"/></sheets></workbook>')
    parts = {
        '[Content_Types].xml': CONTENT_TYPES.format(overrides=(
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd'
            '.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd'
            '.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')),
        '_rels/.rels': _rels(_rel('rId1', 'officeDocument', 'xl/workbook.xml')),
        'xl/workbook.xml': workbook,
        'xl/_rels/workbook.xml.rels': _rels(
            _rel('rId1', 'worksheet', 'worksheets/sheet1.xml')),
        'xl/worksheets/sheet1.xml': sheet,
    }
    return _package(path, parts)


THEME = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office">'
    '<a:themeElements>'
    '<a:clrScheme name="Office"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
    '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
    '<a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
    '<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>'
    '<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>'
    '<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>'
    '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink>'
    '</a:clrScheme>'
    '<a:fontScheme name="Office"><a:majorFont><a:latin typeface="Calibri Light"/>'
    '<a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont>'
    '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
    '<a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
    '<a:lnStyleLst><a:ln><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    '<a:ln><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    '<a:ln><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
    '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>'
    '<a:effectStyle><a:effectLst/></a:effectStyle>'
    '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
    '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
    '</a:fmtScheme></a:themeElements></a:theme>'
)


def build_pptx(path: str, slides: list[tuple[str, list[str]]]) -> str:
    """Minimal but valid deck: one title-shape and one body-shape per slide."""
    parts: dict[str, str] = {}
    overrides = []
    presentation_slides = []
    for index, (title, bullets) in enumerate(slides, start=1):
        shape_title = (
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/>'
            '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="838200" y="365125"/><a:ext cx="10515600" cy="1325563"/>'
            '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>')
        body_paragraphs = ''.join(f'<a:p><a:r><a:t>{line}</a:t></a:r></a:p>' for line in bullets)
        shape_body = (
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Body"/>'
            '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="838200" y="1825625"/><a:ext cx="10515600" cy="4351338"/>'
            '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{body_paragraphs}</p:txBody></p:sp>')
        tree = (f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
                '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                f'{shape_title}{shape_body}</p:spTree></p:cSld>')
        parts[f'ppt/slides/slide{index}.xml'] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            f'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">{tree}</p:sld>')
        parts[f'ppt/slides/_rels/slide{index}.xml.rels'] = _rels(
            _rel('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'))
        presentation_slides.append(
            f'<p:sldId id="{255 + index}" r:id="rId{index + 1}"/>')
        overrides.append(
            f'<Override PartName="/ppt/slides/slide{index}.xml" ContentType="application/vnd'
            '.openxmlformats-officedocument.presentationml.slide+xml"/>')

    layout_tree = ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
                   '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
                   '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm>'
                   '</p:grpSpPr></p:spTree></p:cSld>')
    parts['ppt/slideLayouts/slideLayout1.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" '
        f'preserve="1">{layout_tree}'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    parts['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = _rels(
        _rel('rId1', 'slideMaster', '../slideMasters/slideMaster1.xml'))
    parts['ppt/slideMasters/slideMaster1.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        f'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">{layout_tree}'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" '
        'hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
    parts['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = _rels(
        _rel('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'),
        _rel('rId2', 'theme', '../theme/theme1.xml'))
    parts['ppt/theme/theme1.xml'] = THEME
    parts['ppt/presentation.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'saveSubsetFonts="1">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:sldIdLst>{"".join(presentation_slides)}</p:sldIdLst>'
        '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
        '</p:presentation>')
    presentation_rels = [_rel('rId1', 'slideMaster', 'slideMasters/slideMaster1.xml')]
    for index in range(1, len(slides) + 1):
        presentation_rels.append(_rel(f'rId{index + 1}', 'slide', f'slides/slide{index}.xml'))
    parts['ppt/_rels/presentation.xml.rels'] = _rels(*presentation_rels)
    overrides.extend([
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd'
        '.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd'
        '.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd'
        '.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd'
        '.openxmlformats-officedocument.theme+xml"/>',
    ])
    parts['[Content_Types].xml'] = CONTENT_TYPES.format(overrides=''.join(overrides))
    parts['_rels/.rels'] = _rels(_rel('rId1', 'officeDocument', 'ppt/presentation.xml'))
    return _package(path, parts)


def build_pdf(path: str, title: str, lines: list[str]) -> str:
    """A one-page PDF with an extractable text layer (Helvetica, WinAnsi)."""
    def escape(text: str) -> str:
        return text.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')

    content_lines = [f'BT /F1 18 Tf 72 760 Td ({escape(title)}) Tj ET',
                     'BT /F1 12 Tf 72 720 Td 16 TL']
    for line in lines:
        content_lines.append(f'({escape(line)}) Tj T*')
    content_lines.append('ET')
    stream = '\n'.join(content_lines)
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
        '/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        f'<< /Length {len(stream.encode("latin-1"))} >>\nstream\n{stream}\nendstream',
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    ]
    payload = '%PDF-1.4\n'
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(payload.encode('latin-1')))
        payload += f'{number} 0 obj\n{body}\nendobj\n'
    xref_at = len(payload.encode('latin-1'))
    payload += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'
    for offset in offsets:
        payload += f'{offset:010d} 00000 n \n'
    payload += (f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n'
                f'{xref_at}\n%%EOF\n')
    with open(path, 'wb') as handle:
        handle.write(payload.encode('latin-1'))
    return path


def main() -> None:
    write_text('sentinel.md', SENTINEL_ZH_LINES)
    write_text('plain.txt', [
        '知识服务纯文本夹具', '', SENTINEL + '。', '',
        '本文件用于验证 txt 解析链：按行切分后切片数应大于零。'])
    write_text('page.html', [
        '<!DOCTYPE html>', '<html lang="zh-CN"><head><meta charset="utf-8">',
        '<title>知识服务 HTML 夹具</title></head><body>',
        '<h1>归档策略</h1>', f'<p>{SENTINEL}。</p>',
        '<h2>窗口</h2>', '<p>每日 02:00 至 04:00 执行归档。</p>',
        '<ul><li>热数据 90 天</li><li>冷数据 1 年</li></ul>', '</body></html>'])
    write_text('table.csv', [
        '归档对象,保留策略,备注', '热数据,90 天,在线可查', '冷数据,1 年,需解冻', f'哨兵句,{SENTINEL},用于检索命中判定'])

    build_docx(os.path.join(HERE, 'report.docx'), '归档策略说明',
               [SENTINEL + '。', '热数据保留 90 天，冷数据保留 1 年。'],
               [['热数据', '90 天'], ['冷数据', '1 年']], merged=True)
    build_large_docx(os.path.join(HERE, 'large.docx'))
    build_xlsx(os.path.join(HERE, 'table.xlsx'),
               [['归档对象', '保留策略'], ['热数据', '90 天'], ['冷数据', '1 年'],
                ['哨兵句', SENTINEL]])
    build_pptx(os.path.join(HERE, 'slides.pptx'), [
        ('知识服务 PPTX 夹具', ['归档窗口：每日 02:00 至 04:00', SENTINEL]),
        ('保留策略', ['热数据 90 天', '冷数据 1 年']),
    ])
    build_pdf(os.path.join(HERE, 'manual.pdf'), 'Archive Manual',
              ['The archive window runs from 02:00 to 04:00 every day.',
               'Hot data is kept for 90 days and cold data for 1 year.',
               'Sentinel line for retrieval assertions: archive cycle is 30 days.'])

    for name in sorted(os.listdir(HERE)):
        if name == os.path.basename(__file__) or name == '__pycache__':
            continue
        print(f'{name:16}{os.path.getsize(os.path.join(HERE, name)):>9} bytes')


if __name__ == '__main__':
    main()
