import xml.etree.ElementTree as ETree
from datetime import datetime
import pandas as pd

class outputHandling():

    def __init__(self):
        self.all_data_results = {}
        self.all_data_results_master = {}

    def requestHandler(self, inpXml):
        prstree = ETree.fromstring(inpXml)
        root = prstree

        all_items = []

        for data in root.iter('function'):
            controlid = data.attrib.get('controlid')
            adjustmentno_elem = data.find('.//JOURNAL')
            adjustmentno = adjustmentno_elem.text if adjustmentno_elem is not None else 'MISSING_VENDORID'
            all_items.append([controlid, adjustmentno])

        return pd.DataFrame(all_items, columns=['controlid', 'UNIQUEID'])

    def outRequestHandler(self, outXml):
        prstree_out = ETree.fromstring(outXml)
        root_out = prstree_out

        all_items_out = []
        all_items_out_master = []

        for data in root_out.iter('result'):
            controlid_elem = data.find('controlid')
            status_elem = data.find('status')
            controlid = controlid_elem.text if controlid_elem is not None else 'MISSING_CONTROLID'
            status = status_elem.text if status_elem is not None else 'MISSING_STATUS'

            if status == "failure":
                desc_elem = data.find('errormessage/error/description2')
                description2 = desc_elem.text if desc_elem is not None else 'MISSING_DESCRIPTION2'
                all_items_out.append([controlid, description2])
            else:
                desc_elem = data.find('.//RECORDNO')
                description2 = desc_elem.text if desc_elem is not None else 'MISSING_RECORDNO'

            all_items_out_master.append([controlid, description2])

        df_out = pd.DataFrame(all_items_out, columns=['controlid', 'Message'])
        df_out_master = pd.DataFrame(all_items_out_master, columns=['controlid', 'Message'])

        return [df_out, df_out_master]

    def merge_error_data(self, inxml, outxml, previous_data, previous_data_master, inpSearch, outSearch):
        try:
            inp_handler = self.requestHandler(inxml)
            out_handler = self.outRequestHandler(outxml)

            output = pd.merge(inp_handler, out_handler[0], on='controlid', how='left')
            output = output.drop(['controlid'], axis=1)
            previous_data = pd.concat([previous_data, output], ignore_index=True)

            output_master = pd.merge(inp_handler, out_handler[1], on='controlid', how='left')
            output_master = output_master.drop(['controlid'], axis=1)
            previous_data_master = pd.concat([previous_data_master, output_master], ignore_index=True)

            return previous_data, previous_data_master

        except Exception as e:
            print("Error during merging error data:", str(e))
            return previous_data, previous_data_master

    def writeToExcel(self, wirte_sheet_data, file_name):
        self.all_data_results[file_name] = wirte_sheet_data

    def writeToExcel_master(self, wirte_sheet_data, file_name):
        self.all_data_results_master[file_name] = wirte_sheet_data

    def getAllDataResults(self):
        return self.all_data_results

    def getAllDataResultsMaster(self):
        return self.all_data_results_master
