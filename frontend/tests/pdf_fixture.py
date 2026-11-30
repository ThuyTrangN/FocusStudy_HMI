"""Three-page selectable-text PDF fixture, never a user's document."""
from pypdf import PdfWriter, PdfReader
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject


def write_text_pdf(path):
    writer=PdfWriter()
    for i in range(1,4):
        page=writer.add_blank_page(width=420,height=595)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=DecodedStreamObject()
        stream.set_data(f'BT /F1 18 Tf 30 530 Td (FOCUSSTUDY PAGE {i} OF 3) Tj 0 -40 Td /F1 12 Tf (Selectable text fixture. No participant data.) Tj 0 -40 Td (Page {i}: reading and native viewer acceptance.) Tj ET'.encode('ascii'))
        page[NameObject('/Contents')]=writer._add_object(stream)
    writer.write(path)
    reader=PdfReader(path)
    assert len(reader.pages)==3
    assert all(f'PAGE {i} OF 3' in page.extract_text() for i,page in enumerate(reader.pages,1))
