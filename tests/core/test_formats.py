import importlib

from avid.core.formats import FORMAT_BY_MIME, FORMAT_BY_SUFFIX, FORMATS, format_of


def test_every_format_has_a_reader_and_no_suffix_or_type_is_claimed_twice():
    for fmt in FORMATS:
        assert callable(importlib.import_module(f"avid.core.metadata.{fmt.reader}").read)
        assert format_of(f"Book{fmt.suffixes[0].upper()}") == fmt.name
    assert len(FORMAT_BY_SUFFIX) == sum(len(f.suffixes) for f in FORMATS)
    assert len(FORMAT_BY_MIME) == sum(len(f.media_types) for f in FORMATS)
