from tests.helpers import FakeUpload, make_pdf_bytes
from services.document_service import DocumentService


def service(make_store, fake_embedding):
    return DocumentService(vector_store=make_store(), embedding_model=fake_embedding)


def test_process_indexes_pages_with_metadata(make_store, fake_embedding, pdf_upload):
    svc = service(make_store, fake_embedding)

    result = svc.process([pdf_upload()])

    assert result["success"] and result["pages"] == 2 and result["chunks"] >= 2
    chunk = svc.vector_store.get_all_chunks()[0]
    assert chunk["metadata"]["source"] == "notes.pdf"
    assert chunk["metadata"]["page"] == 1


def test_multiple_files_are_indexed_together(make_store, fake_embedding, pdf_upload):
    svc = service(make_store, fake_embedding)

    result = svc.process([pdf_upload("a.pdf"), pdf_upload("b.pdf")])

    sources = {c["metadata"]["source"] for c in svc.vector_store.get_all_chunks()}
    assert sources == {"a.pdf", "b.pdf"}
    assert result["file_name"] == "a.pdf, b.pdf"


def test_new_upload_replaces_old_document(make_store, fake_embedding, pdf_upload):
    svc = service(make_store, fake_embedding)
    svc.process([pdf_upload("old.pdf")])

    svc.process([pdf_upload("new.pdf")])

    assert {c["metadata"]["source"] for c in svc.vector_store.get_all_chunks()} == {"new.pdf"}


def test_failed_upload_keeps_previous_document(make_store, fake_embedding, pdf_upload):
    svc = service(make_store, fake_embedding)
    svc.process([pdf_upload("good.pdf")])
    before = svc.vector_store.count()

    blank = FakeUpload("blank.pdf", make_pdf_bytes(["", ""]))
    result = svc.process([blank])

    assert not result["success"]
    assert svc.vector_store.count() == before


def test_validation_messages(make_store, fake_embedding):
    svc = service(make_store, fake_embedding)

    assert not svc.process([FakeUpload("virus.exe", b"x")])["success"]
    assert not svc.process([FakeUpload("broken.pdf", b"not a pdf")])["success"]
    assert not svc.process([])["success"]


def test_signature_changes_with_content(pdf_upload):
    first = pdf_upload(pages=("one",))
    second = pdf_upload(pages=("two",))

    assert DocumentService.signature([first]) != DocumentService.signature([second])
    assert DocumentService.signature([first]) == DocumentService.signature([first])
