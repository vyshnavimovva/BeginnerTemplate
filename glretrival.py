"""
Retrieve Sage Intacct Journal Entry *headers* (GLBATCH) like the UI:
- No. (RECORDNO) | Journal (JOURNAL) | Posting date | State | Description | Created by | When created | Batch No
- Optional: sample Reference number & Memo from GLENTRY (first line per batch)

Requires:
  - config.ini (your existing file)
  - XMLRequestClient.py (your existing file)
  - generateapisession.py (your existing file)
"""

import configparser
import time
import uuid
from typing import List, Dict, Optional, Tuple
import pandas as pd
from xml.dom.minidom import Document

from XMLRequestClient import XMLRequestClient
from generate_api_session_id import GenerateSession


# --------------------------
# Core retriever
# --------------------------
class GLHeaderRetriever:
    def __init__(self, cfg: configparser.ConfigParser):
        d = cfg["details"]
        self.sender_id = d.get("senderId", "")
        self.sender_pwd = d.get("senderPassword", "")
        self.user_id = d.get("user_id", "")
        self.user_pwd = d.get("user_password", "")
        self.company_id = d.get("company_id", "")
        self.location_id = d.get("location_id", "")
        self.session_id = (d.get("session_id") or "").strip() or None

        self.xml_client = XMLRequestClient()
        self.pagesize = 1000  # maximum

    # ---------- Public ----------
    def ensure_session(self):
        if self.session_id:
            return
        sess = GenerateSession(xml_client=self.xml_client)
        sid, code = sess.get_session(
            self.sender_id, self.sender_pwd,
            self.user_id, self.user_pwd,
            self.company_id, self.location_id
        )
        if code != 200:
            raise RuntimeError(f"Failed to obtain session: {sid}")
        self.session_id = sid

    def fetch_headers(
        self,
        date_from: str,            # 'YYYY-MM-DD'
        date_to: str,              # 'YYYY-MM-DD'
        journal_symbol: Optional[str] = None,  # e.g., 'PYRJ'
        state: Optional[str] = None,           # e.g., 'Draft' or 'Posted'
        include_reference_sample: bool = True
    ) -> pd.DataFrame:
        """
        Returns a DataFrame with columns similar to the UI.
        """
        self.ensure_session()

        where_parts = [f"POSTINGDATE >= '{date_from}'", f"POSTINGDATE <= '{date_to}'"]
        if journal_symbol:
            where_parts.append(f"JOURNAL = '{journal_symbol}'")
        if state:
            where_parts.append(f"STATE = '{state}'")
        where = " AND ".join(where_parts)

        fields = [
            "RECORDNO", "JOURNAL", "POSTINGDATE", "STATE", "DESCRIPTION",
            "CREATEDBY", "WHENCREATED", "BATCHNO"
        ]

        # First page
        xml_first = self._xml_read_by_query("GLBATCH", fields, where)
        dom = self.xml_client.post(xml_first)
        rows, result_id = self._extract_rows(dom, fields)

        # Subsequent pages
        while result_id:
            xml_more = self._xml_read_more(result_id)
            dom = self.xml_client.post(xml_more)
            page_rows, result_id = self._extract_rows(dom, fields)
            rows.extend(page_rows)

        if not rows:
            return pd.DataFrame(columns=[
                "No.", "Journal", "Posting date", "State", "Description",
                "Created by", "When created", "Batch No", "Reference (sample)", "Memo (sample)"
            ])

        df = pd.DataFrame(rows).rename(columns={
            "RECORDNO": "No.",
            "JOURNAL": "Journal",
            "POSTINGDATE": "Posting date",
            "STATE": "State",
            "DESCRIPTION": "Description",
            "CREATEDBY": "Created by",
            "WHENCREATED": "When created",
            "BATCHNO": "Batch No",
        })

        # Optional: sample a Reference/Memo from GLENTRY per batch (to mimic detail screen "Reference number")
        if include_reference_sample:
            ref_df = self._reference_samples(df["Batch No"].dropna().astype(str).unique().tolist())
            if not ref_df.empty:
                df = df.merge(ref_df, how="left", left_on="Batch No", right_on="BATCHNO")
                df = df.drop(columns=["BATCHNO"]).rename(columns={
                    "DOCNUMBER": "Reference (sample)",
                    "TRX_DESCRIPTION": "Memo (sample)"
                })
            else:
                df["Reference (sample)"] = None
                df["Memo (sample)"] = None

        # Sort like the grid
        df["Posting date"] = pd.to_datetime(df["Posting date"], errors="coerce")
        df = df.sort_values(by=["Posting date", "No."], kind="mergesort").reset_index(drop=True)
        return df

    # ---------- XML builders ----------
    def _xml_control(self) -> Document:
        doc = Document()
        request = doc.createElement("request")
        doc.appendChild(request)

        control = doc.createElement("control")
        request.appendChild(control)

        def add(tag, text):
            el = doc.createElement(tag)
            el.appendChild(doc.createTextNode(text))
            control.appendChild(el)

        add("senderid", str(self.sender_id))
        add("password", str(self.sender_pwd))
        add("controlid", f"ctrl-{int(time.time())}")
        add("uniqueid", "false")
        add("dtdversion", "3.0")
        add("includewhitespace", "false")
        return doc

    def _xml_auth_block(self, doc: Document, request_el):
        operation = doc.createElement("operation")
        request_el.appendChild(operation)

        authentication = doc.createElement("authentication")
        sessionid = doc.createElement("sessionid")
        sessionid.appendChild(doc.createTextNode(self.session_id))
        authentication.appendChild(sessionid)
        operation.appendChild(authentication)

        content = doc.createElement("content")
        operation.appendChild(content)
        return content

    def _xml_read_by_query(self, obj: str, fields: List[str], where: str) -> str:
        # Build the request using minidom to match your other code
        doc = self._xml_control()  # returns a Document with <request><control>... already
        request_el = doc.getElementsByTagName("request")[0]

        # <operation><authentication><sessionid>...</sessionid></authentication><content>...</content>
        content = self._xml_auth_block(doc, request_el)

        # <function controlid="..."><readByQuery>...</readByQuery></function>
        function = doc.createElement("function")
        function.setAttribute("controlid", f"rbq-{uuid.uuid4()}")
        content.appendChild(function)

        rbq = doc.createElement("readByQuery")
        function.appendChild(rbq)

        # REQUIRED ORDER:
        # 1) object
        el = doc.createElement("object")
        el.appendChild(doc.createTextNode(obj))
        rbq.appendChild(el)

        # 2) query
        el = doc.createElement("query")
        el.appendChild(doc.createTextNode(where))
        rbq.appendChild(el)

        # 3) pagesize
        el = doc.createElement("pagesize")
        el.appendChild(doc.createTextNode(str(self.pagesize)))
        rbq.appendChild(el)

        # 4) fields (comma-separated)
        el = doc.createElement("fields")
        el.appendChild(doc.createTextNode(",".join(fields)))
        rbq.appendChild(el)

        # 5) (optional) returnFormat
        # el = doc.createElement("returnFormat")
        # el.appendChild(doc.createTextNode("xml"))
        # rbq.appendChild(el)

        return doc.toprettyxml()


    def _xml_read_more(self, result_id: str) -> str:
        doc = self._xml_control()
        request_el = doc.getElementsByTagName("request")[0]
        content = self._xml_auth_block(doc, request_el)

        function = doc.createElement("function")
        function.setAttribute("controlid", f"readMore-{uuid.uuid4()}")
        content.appendChild(function)

        rm = doc.createElement("readMore")
        function.appendChild(rm)

        rid = doc.createElement("resultId")
        rid.appendChild(doc.createTextNode(result_id))
        rm.appendChild(rid)

        return doc.toprettyxml()

    # ---------- Parsing ----------
    def _extract_rows(self, dom, fields: List[str]) -> Tuple[List[Dict], Optional[str]]:
        def first_text(nodes):
            if nodes and nodes[0].firstChild:
                return nodes[0].firstChild.nodeValue
            return None

        # Failure?
        status = first_text(dom.getElementsByTagName("status"))
        if status == "failure":
            err = first_text(dom.getElementsByTagName("description2")) or "Unknown error"
            raise RuntimeError(f"Intacct readByQuery failed: {err}")

        # Records
        rows: List[Dict] = []
        data_nodes = dom.getElementsByTagName("data")
        if data_nodes:
            records = data_nodes[0].getElementsByTagName("record")
            for rec in records:
                row = {}
                for f in fields:
                    val = first_text(rec.getElementsByTagName(f))
                    row[f] = val
                rows.append(row)

        result_id = first_text(dom.getElementsByTagName("resultId"))
        return rows, result_id

    # ---------- Optional: sample reference/memo from GLENTRY ----------
    def _reference_samples(self, batchnos: List[str]) -> pd.DataFrame:
        if not batchnos:
            return pd.DataFrame(columns=["BATCHNO", "DOCNUMBER", "TRX_DESCRIPTION"])

        # chunk IN list to be safe
        chunks = [batchnos[i:i+100] for i in range(0, len(batchnos), 100)]
        out_rows: List[Dict] = []
        fields = ["BATCHNO", "DOCNUMBER", "TRX_DESCRIPTION"]

        for ch in chunks:
            ors = " OR ".join([f"BATCHNO = '{b}'" for b in ch])
            where = f"({ors})"
            xml = self._xml_read_by_query("GLENTRY", fields, where)
            dom = self.xml_client.post(xml)
            rows, _ = self._extract_rows(dom, fields)
            out_rows.extend(rows)

        if not out_rows:
            return pd.DataFrame(columns=["BATCHNO", "DOCNUMBER", "TRX_DESCRIPTION"])

        df = pd.DataFrame(out_rows)
        # One sample per batch
        df = df.sort_values(by=["BATCHNO"]).groupby("BATCHNO", as_index=False).first()
        return df[["BATCHNO", "DOCNUMBER", "TRX_DESCRIPTION"]]


# --------------------------
# Simple runner
# --------------------------
def run(
    date_from: str,
    date_to: str,
    journal_symbol: Optional[str] = None,   # e.g., "PYRJ"
    state: Optional[str] = None,            # "Draft" / "Posted"
    include_reference_sample: bool = True,
    export_csv: str = "gl_journal_headers.csv",
    export_xlsx: Optional[str] = None
):
    cfg = configparser.ConfigParser()
    cfg.read("config.ini")

    retriever = GLHeaderRetriever(cfg)
    df = retriever.fetch_headers(
        date_from=date_from,
        date_to=date_to,
        journal_symbol=journal_symbol,
        state=state,
        include_reference_sample=include_reference_sample
    )

    if df.empty:
        print("No journal headers found for the given filters.")
        return df

    print(df.head(10).to_string(index=False))
    df.to_csv(export_csv, index=False)
    if export_xlsx:
        df.to_excel(export_xlsx, index=False)
    print(f"\nSaved CSV: {export_csv}" + (f" | Excel: {export_xlsx}" if export_xlsx else ""))
    return df


if __name__ == "__main__":
    # EXAMPLE: match your screenshot for Payroll Journal (PYRJ), any state, broad date range
        run(
        date_from="2023-01-01",
        date_to="2025-12-31",
        journal_symbol="PYRJ",
        state=None,
        include_reference_sample=True,
        export_csv="gl_journal_headers.csv",
        export_xlsx="gl_journal_headers.xlsx",
    )
