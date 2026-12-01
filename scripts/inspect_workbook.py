"""Read XLSM ZIP/XML without Excel, macro execution, refresh, or source writes."""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import posixpath
import re
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "림바시_편성플래너_v2.xlsm"
OUT = ROOT / "docs" / "evidence" / "xlsm"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def col_number(label):
    result = 0
    for letter in label:
        result = result * 26 + ord(letter) - 64
    return result


def relations(zf, parent):
    folder, name = posixpath.split(parent)
    relpath = posixpath.join(folder, "_rels", name + ".rels")
    if relpath not in zf.namelist():
        return {}
    return {
        el.attrib["Id"]: (
            el.attrib["Target"].lstrip("/") if el.attrib["Target"].startswith("/")
            else posixpath.normpath(posixpath.join(folder, el.attrib["Target"]))
        )
        for el in ET.fromstring(zf.read(relpath))
        if el.attrib.get("TargetMode") != "External"
    }


def inspect():
    original = SOURCE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    raw_dir, table_dir = OUT / "raw", OUT / "tables"
    raw_dir.mkdir(exist_ok=True)
    table_dir.mkdir(exist_ok=True)
    extracted = []

    def save_raw(name, data):
        target = raw_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        extracted.append({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(data), "bytes": len(data)})

    with zipfile.ZipFile(io.BytesIO(original)) as zf:
        for name in ["xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/connections.xml", "customXml/item1.xml"]:
            save_raw(name, zf.read(name))
        mashup_xml = ET.fromstring(zf.read("customXml/item1.xml"))
        node = next(el for el in mashup_xml.iter() if el.tag.rsplit("}", 1)[-1] == "DataMashup")
        mashup = base64.b64decode(node.text.strip())
        size = struct.unpack_from("<I", mashup, 4)[0]
        if size > len(mashup) - 8:
            raise ValueError("DataMashup ZIP length exceeds payload")
        with zipfile.ZipFile(io.BytesIO(mashup[8:8 + size])) as inner:
            m_data = inner.read("Formulas/Section1.m")
        save_raw("Formulas/Section1.m", m_data)
        m_text = m_data.decode("utf-8-sig")
        urls = sorted(set(re.findall(r'https?://[^\s"<>]+', m_text)))
        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            shared = ["".join(el.itertext()) for el in ET.fromstring(zf.read("xl/sharedStrings.xml"))]

        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        wb_rel = relations(zf, "xl/workbook.xml")
        sheets, tables = [], []
        for sheet in workbook.findall("s:sheets/s:sheet", NS):
            sheet_path = wb_rel[sheet.attrib[REL]]
            tree = ET.fromstring(zf.read(sheet_path))
            cells = {}
            for c in tree.findall(".//s:sheetData/s:row/s:c", NS):
                value = c.findtext("s:v", default="", namespaces=NS)
                if c.attrib.get("t") == "s" and value:
                    value = shared[int(value)]
                elif c.attrib.get("t") == "inlineStr":
                    value = "".join(c.find("s:is", NS).itertext())
                if value != "":
                    cells[c.attrib["r"]] = value
            sheet_info = {"name": sheet.attrib["name"], "xml_path": sheet_path,
                          "visibility": sheet.attrib.get("state", "visible"),
                          "dimension": tree.find("s:dimension", NS).attrib.get("ref"),
                          "nonempty_cached_cells": len(cells)}
            sheets.append(sheet_info)
            sheet_rel = relations(zf, sheet_path)
            for part in tree.findall("s:tableParts/s:tablePart", NS):
                table_path = sheet_rel[part.attrib[REL]]
                table = ET.fromstring(zf.read(table_path))
                save_raw(table_path, zf.read(table_path))
                start, end = table.attrib["ref"].split(":")
                ca, ra = re.fullmatch(r"([A-Z]+)(\d+)", start).groups()
                cb, rb = re.fullmatch(r"([A-Z]+)(\d+)", end).groups()
                low, high = col_number(ca), col_number(cb)
                lookup = {}
                for address, value in cells.items():
                    col, row = re.fullmatch(r"([A-Z]+)(\d+)", address).groups()
                    lookup[(int(row), col_number(col))] = value
                rows = [[lookup.get((r, c), "") for c in range(low, high + 1)]
                        for r in range(int(ra), int(rb) + 1)]
                csv_path = table_dir / f"{table.attrib['id']}_{table.attrib['name']}.csv"
                with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
                    csv.writer(stream).writerows(rows)
                tables.append({"name": table.attrib["name"], "sheet": sheet.attrib["name"],
                               "range": table.attrib["ref"], "xml_path": table_path,
                               "header_rows": int(table.attrib.get("headerRowCount", "1")),
                               "totals_rows": int(table.attrib.get("totalsRowCount", "0")),
                               "cached_body_rows": len(rows) - int(table.attrib.get("headerRowCount", "1")) - int(table.attrib.get("totalsRowCount", "0")),
                               "columns": [c.attrib["name"] for c in table.findall("s:tableColumns/s:tableColumn", NS)],
                               "csv": csv_path.relative_to(ROOT).as_posix(), "csv_sha256": sha(csv_path.read_bytes())})
        connections = [dict(el.attrib) for el in ET.fromstring(zf.read("xl/connections.xml"))]
    after = sha(SOURCE.read_bytes())
    if after != sha(original):
        raise RuntimeError("Source hash changed during inspection")
    result = {"inspected_at": datetime.now(timezone.utc).isoformat(), "source": SOURCE.name,
              "source_sha256_before": sha(original), "source_sha256_after": after,
              "expected_sha256": "3a057ef352506aaff35bfd327a204542739dc9520f78750053c09697a763d8d7",
              "source_matches_handoff": sha(original) == "3a057ef352506aaff35bfd327a204542739dc9520f78750053c09697a763d8d7",
              "method": "zip_xml_static_cached_values_only", "macros_executed": False,
              "connections_refreshed": False, "vba_static_analysis": False,
              "counts": {"sheets": len(sheets), "tables": len(tables), "connections": len(connections)},
              "sheets": sheets, "tables": tables, "connections": connections,
              "query_urls": urls, "extracted_parts": extracted,
              "limitations": ["Cached body rows are not verified entity counts.",
                              "No Excel formula calculation, remote refresh, or VBA analysis.",
                              "CSV values are extracted literals; open as text to avoid formula interpretation."]}
    dump(OUT / "manifest.json", result)
    print(json.dumps({"counts": result["counts"], "source_matches_handoff": result["source_matches_handoff"],
                      "tables": [{k: t[k] for k in ("name", "sheet", "cached_body_rows", "columns")} for t in tables],
                      "urls": urls}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    inspect()
