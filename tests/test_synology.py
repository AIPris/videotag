"""PhotosClient, the HTTP client, against a fake HTTP session: no network."""
import pytest
import requests

from videotag import synology
from videotag.credentials import Credentials
from videotag.synology import PhotosClient, SynologyError

LOGIN = Credentials("svc-account", "s3cret-pass", "https://nas.example.com")
SID = "SECRET-SESSION-ID"
SECRETS = (SID, "s3cret-pass", "nas.example.com", "webapi")  # what no error message may carry


class Answer:
    """One HTTP answer: a JSON payload, or a stream of chunks (an exception among them breaks the stream)."""

    def __init__(self, payload=None, chunks=(), content_type="application/json", status=200):
        self.payload, self.chunks, self.status = payload, chunks, status
        self.headers = {"Content-Type": content_type}

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"{self.status} Server Error for url: https://nas.example.com/webapi/entry.cgi?_sid={SID}")

    def iter_content(self, size):
        for chunk in self.chunks:
            if isinstance(chunk, BaseException):
                raise chunk
            yield chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHTTP:
    """Stands in for requests.Session: answers in order, and keeps what was asked."""

    def __init__(self, *answers):
        self.answers, self.asked, self.requests = list(answers), [], []

    def post(self, url, **kwargs):
        return self._answer(url, kwargs)

    def get(self, url, **kwargs):
        return self._answer(url, kwargs)

    def _answer(self, url, kwargs):
        self.asked.append(kwargs.get("data") or kwargs.get("params"))
        self.requests.append((url, kwargs))
        assert self.answers, "the client asked more than the test expected"
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


def ok(**data):
    return Answer({"success": True, "data": data})


def client_with(*answers) -> tuple[PhotosClient, FakeHTTP]:
    """A client that is logged in (session SID) and talks to a fake NAS giving these answers."""
    http = FakeHTTP(ok(sid=SID, synotoken="token"), *answers)
    client = PhotosClient(LOGIN)
    client._http = http
    client.__enter__()
    return client, http


def leaks(message: str) -> list[str]:
    return [secret for secret in SECRETS if secret in message]


def unreachable():
    return requests.ConnectionError(f"HTTPSConnectionPool(host='nas.example.com'): /webapi/entry.cgi?_sid={SID}")


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(synology, "BACKOFF_SECONDS", (0, 0))


# -- reading ------------------------------------------------------------------------------------------------------

def test_the_description_of_an_item_photos_no_longer_has_is_none():
    client, _ = client_with(ok(list=[]))
    assert client.item_description(99) is None


def test_the_description_of_an_item_is_its_text():
    client, _ = client_with(ok(list=[{"additional": {"description": "Mine."}}]))
    assert client.item_description(1) == "Mine."


@pytest.mark.parametrize("total", [0, 2, 3, 6, 7])
def test_a_listing_is_returned_whole_whatever_its_size_including_an_exact_multiple_of_the_page(monkeypatch, total):
    monkeypatch.setattr(synology, "PAGE_SIZE", 3)
    rows = [{"id": n} for n in range(total)]
    pages = [rows[start:start + 3] for start in range(0, total + 1, 3)]  # a full last page is followed by an empty one
    client, http = client_with(*[ok(list=page) for page in pages])
    assert client.items() == rows
    assert [asked["offset"] for asked in http.asked[1:]] == [3 * n for n in range(len(pages))]


# -- errors never carry the session id, the password or the address ---------------------------------------------

def test_a_request_that_fails_on_the_way_says_so_without_the_address_or_the_session():
    client, _ = client_with(unreachable(), unreachable(), unreachable())
    with pytest.raises(SynologyError) as raised:
        client.tags()
    assert "ConnectionError" in str(raised.value) and leaks(str(raised.value)) == []


def test_an_error_answer_gives_its_code_and_nothing_else():
    client, _ = client_with(Answer({"success": False, "error": {"code": 120}}))
    with pytest.raises(SynologyError) as raised:
        client.tags()
    assert raised.value.code == 120 and "120" in str(raised.value) and leaks(str(raised.value)) == []


def test_an_answer_that_is_not_json_is_an_error_without_secrets():
    client, _ = client_with(Answer(ValueError(f"Expecting value: {SID}")))
    with pytest.raises(SynologyError) as raised:
        client.tags()
    assert leaks(str(raised.value)) == []


def test_a_failed_login_never_shows_the_password():
    client = PhotosClient(LOGIN)
    client._http = FakeHTTP(requests.ConnectionError("POST https://nas.example.com/webapi/auth.cgi passwd=s3cret-pass"))
    with pytest.raises(SynologyError) as raised:
        client.__enter__()
    assert leaks(str(raised.value)) == []


def test_a_crop_is_uploaded_as_the_photos_web_page_sends_it():
    """The session id goes in the query only, the face id in the form, and the picture as the file `blob`."""
    client, http = client_with(ok())
    client.upload_face_crop(301, b"jpeg bytes")
    url, sent = http.requests[-1]
    assert url == "https://nas.example.com/webapi/entry.cgi"
    assert sent["params"] == {"api": "SYNO.Foto.Upload.Face", "method": "upload", "version": "1", "_sid": SID}
    assert sent["data"] == {"api": "SYNO.Foto.Upload.Face", "method": "upload", "version": "1", "face_id": "301"}
    assert sent["files"] == {"file": ("blob", b"jpeg bytes", "image/jpeg")}
    assert sent["headers"] == {"X-SYNO-TOKEN": "token"}


def test_a_failed_crop_upload_never_shows_the_session():
    client, _ = client_with(requests.ConnectionError(f"https://nas.example.com/webapi/entry.cgi?_sid={SID}"))
    with pytest.raises(SynologyError) as raised:
        client.upload_face_crop(301, b"jpeg")
    assert leaks(str(raised.value)) == []


# -- downloads ------------------------------------------------------------------------------------------------------

def test_a_download_streams_the_file_to_its_place(tmp_path):
    client, _ = client_with(Answer(chunks=[b"abc", b"def"], content_type="video/mp4"))
    assert client.download(1, tmp_path / "clip.mp4").read_bytes() == b"abcdef"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["clip.mp4"]


@pytest.mark.parametrize("breaks", [requests.ConnectionError(f"https://nas.example.com/?_sid={SID}"),
                                    OSError(28, "No space left on device")])
def test_a_download_that_breaks_off_leaves_neither_the_file_nor_a_part(tmp_path, breaks):
    client, _ = client_with(*[Answer(chunks=[b"abc", breaks], content_type="video/mp4")] * 3)  # tried 3 times
    with pytest.raises((SynologyError, OSError)) as raised:
        client.download(1, tmp_path / "clip.mp4")
    assert list(tmp_path.iterdir()) == [] and leaks(str(raised.value)) == []


def test_a_download_the_nas_answers_with_an_error_status_leaves_nothing_and_no_secrets(tmp_path):
    client, _ = client_with(Answer(status=500, content_type="text/html"))
    with pytest.raises(SynologyError) as raised:
        client.download(1, tmp_path / "clip.mp4")
    assert list(tmp_path.iterdir()) == [] and leaks(str(raised.value)) == []


def test_a_json_answer_to_a_download_is_refused_and_nothing_is_kept(tmp_path):
    client, _ = client_with(Answer({"success": False, "error": {"code": 120}}, chunks=[b'{"success":false}'],
                                   content_type="application/json; charset=utf-8"))
    with pytest.raises(SynologyError, match="refused"):
        client.download(1, tmp_path / "clip.mp4")
    assert list(tmp_path.iterdir()) == []


# -- a NAS that is briefly away, and a session that ends during a long run -------------------------------------------

def test_a_read_is_tried_again_when_the_nas_could_not_be_reached(caplog):
    client, http = client_with(unreachable(), unreachable(), ok(list=[{"id": 1}]))
    with caplog.at_level("WARNING", logger="videotag"):
        assert client.tags() == [{"id": 1}]
    assert len(http.asked) == 4 and "trying again" in caplog.text and leaks(caplog.text) == []


def test_the_first_login_is_one_attempt_so_a_wrong_address_is_reported_at_once():
    """It is what `credentials set`, the account form and doctor wait for; only a long run needs to ride out a blip."""
    client = PhotosClient(LOGIN)
    client._http = FakeHTTP(unreachable(), ok(sid=SID, synotoken="token"))
    with pytest.raises(SynologyError, match="ConnectionError"):
        client.__enter__()
    assert len(client._http.answers) == 1


def test_logging_in_again_during_a_run_rides_out_a_blip():
    client, http = client_with(Answer({"success": False, "error": {"code": 119}}), unreachable(),
                               ok(sid="NEW-SID", synotoken="t2"), ok(list=[]))
    assert client.tags() == [] and http.asked[-1]["_sid"] == "NEW-SID"


def test_a_read_gives_up_after_a_few_tries():
    client, http = client_with(unreachable(), unreachable(), unreachable(), ok(list=[]))
    with pytest.raises(SynologyError):
        client.tags()
    assert len(http.answers) == 1  # the fourth answer was never asked for


def test_a_write_is_never_tried_twice_because_its_lost_answer_may_hide_a_done_write():
    client, http = client_with(unreachable(), ok())
    with pytest.raises(SynologyError):
        client.add_face(1, 7, (0.1, 0.1, 0.2, 0.2))
    assert len(http.answers) == 1


@pytest.mark.parametrize("code", [106, 107, 119])
def test_an_ended_session_is_renewed_once_and_the_call_is_made_again(code):
    client, http = client_with(Answer({"success": False, "error": {"code": code}}), ok(sid="NEW-SID", synotoken="t2"),
                               ok(list=[{"id": 1}]))
    assert client.tags() == [{"id": 1}]
    assert http.asked[2]["method"] == "login" and http.asked[3]["_sid"] == "NEW-SID"


def test_a_write_refused_for_an_ended_session_is_made_again_after_logging_in():
    client, http = client_with(Answer({"success": False, "error": {"code": 119}}), ok(sid="NEW-SID", synotoken="t2"), ok())
    client.add_tag(1, 42)
    assert http.asked[3]["_sid"] == "NEW-SID" and http.asked[3]["method"] == "add_tag"


def test_a_session_that_ends_again_right_after_logging_in_is_an_error_not_a_loop():
    ended = Answer({"success": False, "error": {"code": 119}})
    client, http = client_with(ended, ok(sid="NEW-SID", synotoken="t2"), ended, ok(sid="X", synotoken="t3"))
    with pytest.raises(SynologyError) as raised:
        client.tags()
    assert raised.value.code == 119 and len(http.answers) == 1


def test_a_download_is_tried_again_when_the_nas_could_not_be_reached(tmp_path):
    client, _ = client_with(Answer(chunks=[b"ab", unreachable()], content_type="video/mp4"),
                            Answer(chunks=[b"abc"], content_type="video/mp4"))
    assert client.download(1, tmp_path / "clip.mp4").read_bytes() == b"abc"


def test_a_download_refused_for_an_ended_session_is_made_again_after_logging_in(tmp_path):
    client, http = client_with(Answer({"success": False, "error": {"code": 119}}, content_type="application/json"),
                               ok(sid="NEW-SID", synotoken="t2"), Answer(chunks=[b"abc"], content_type="video/mp4"))
    assert client.download(1, tmp_path / "clip.mp4").read_bytes() == b"abc"
    assert http.asked[3]["_sid"] == "NEW-SID"
