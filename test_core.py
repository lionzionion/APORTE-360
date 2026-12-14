import unittest
from finance import calculate
from importer import extract
class FinanceTest(unittest.TestCase):
    def test_example(self):
        a=calculate(dict(sale='5000',materials='2500',freight='200',other='0',tax='17',commission='5',investorRate='40',minMargin='0',days='40',maxDays='90',confirmed=True))
        self.assertEqual(a['status'],'INVIÁVEL')
        self.assertEqual(a['result']['cost'],380000)
        self.assertEqual(a['result']['residual'],-32000)
    def test_missing(self):
        self.assertEqual(calculate({'sale':'5000'})['status'],'PENDENTE')
    def test_xml(self):
        xml=b'<NFe><infNFe Id="NFe123"><det><prod><xProd>Luva</xProd><qCom>100</qCom><vUnCom>25</vUnCom><vProd>2500</vProd></prod></det><total><ICMSTot><vNF>2500</vNF></ICMSTot></total></infNFe></NFe>'
        a=extract(xml,'sample.xml')
        self.assertEqual(a['sale'],'2500')
        self.assertEqual(len(a['items']),1)
    def test_pdf(self):
        import fitz
        doc=fitz.open();page=doc.new_page()
        page.insert_text((40,50),'1 Luva industrial 100 25,00 2.500,00')
        page.insert_text((40,80),'VALOR TOTAL DO PEDIDO: R$ 2.500,00')
        a=extract(doc.tobytes(),'sample.pdf')
        doc.close()
        self.assertEqual(len(a['items']),1)
        self.assertEqual(a['sale'],'2500.00')
if __name__=='__main__': unittest.main()
