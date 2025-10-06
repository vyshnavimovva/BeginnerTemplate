import urllib.request
from xml.dom.minidom import parse

ENDPOINT_URL = "https://api.intacct.com/ia/xml/xmlgw.phtml"
TIMEOUT = 100

class XMLRequestClient:

    def __init__(self):
        pass

    @staticmethod
    def post(xml_string):
        if not isinstance(xml_string, str):
            raise TypeError("Expected XML request as string.")

        headers = {'Content-type': 'application/xml'}
        data = xml_string.encode("utf-8")  # Encode string to bytes

        req = urllib.request.Request(ENDPOINT_URL, data=data, headers=headers, method='POST')

        try:
            result = urllib.request.urlopen(req, timeout=TIMEOUT)

            if result.getcode() != 200:
                raise Exception("Received HTTP status code: " + str(result.getcode()))

            response = parse(result)
            return response

        except Exception as e:
            print("Error posting XML request:", e)
            raise
