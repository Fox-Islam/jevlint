"""
What the API accepted and refused when each shape was sent to it by hand, on
2026-12-16 against `jev-1.13.0`, `jev-1.14.0` and `jev-1.16.0`.
"""
import json

import pytest
from conftest import FakeClient

from jevlint.catalogue import Catalogue
from jevlint.errors import JevLintError
from jevlint.linter import Linter
from jevlint.probe import Probe
from jevlint.query import Query
from jevlint.report import Report
from jevlint.static_linter import StaticLinter

BOX = {
    'state': {'photo': 'img-1'},
    'assets': {'img-1': {'type': 'image', 'format': 'png', 'data_base64': 'aGk='}},
    'questions': {'mug': {'type': 'box', 'instructions': 'the coffee mug in `photo`'}},
}


def ids(body, jev='1.16'):
    catalogue = Catalogue.load().for_jev(jev)
    report = Report(source='test', catalogue_version=catalogue.version)
    StaticLinter(catalogue).run(Query.from_json(json.dumps(body)), report)

    return [finding.check_id for finding in report.findings()]


def choice(criteria):
    return {'state': 'Charged twice.', 'questions': {'q': {
        'type': 'choice', 'instructions': 'Which team should handle this message?', 'criteria': criteria,
    }}}


def score(criteria):
    return {'state': 'Charged twice.', 'questions': {'q': {
        'type': 'score', 'instructions': 'How severe is the problem described?', 'criteria': criteria,
    }}}


def levels(count):
    return [f'Level {index} of the rubric' for index in range(count)]


def test_a_box_is_taken_from_the_version_that_answers_one():
    assert ids(BOX, '1.13') == ['question/unknown-type']
    assert ids(BOX, '1.14') == []
    assert ids(BOX, '1.16') == []


def test_a_box_with_no_image_is_reported():
    without = {key: value for key, value in BOX.items() if key != 'assets'}

    assert ids(without, '1.14') == ['box/no-image']
    assert ids({**without, 'assets': {}}, '1.16') == ['box/no-image']
    assert ids(without, '1.13') == ['question/unknown-type']


@pytest.mark.parametrize(('body', 'expected'), [
    (choice({'billing': {'covers': ['charges']}, 'other': {'covers': ['anything else']}}), []),
    (choice({'billing': ['charges'], 'other': ['anything else']}), []),
    (choice({'billing': 1, 'other': 'Anything else'}), ['choice/description-not-text']),
    (choice({'billing': True, 'other': 'Anything else'}), ['choice/description-not-text']),
    (score([{'means': 'cosmetic'}, {'means': 'money lost'}]), []),
    (score([None, 'Money lost']), ['score/levels-not-text']),
    (score([1, 'Money lost']), ['score/levels-not-text']),
    (score([1, 2]), ['score/numeric-levels']),
    (score(levels(10)), []),
    (score(levels(11)), ['score/too-many-levels']),
])
def test_criteria_are_reported_where_the_api_refuses_them(body, expected):
    assert ids(body) == expected


def test_a_catch_all_is_recognised_inside_a_structured_description():
    body = choice({'billing': {'covers': ['charges']}, 'misc': {'covers': ['anything else']}})

    assert Query.from_json(json.dumps(body)).questions[0].has_fallback_option() is True


@pytest.mark.parametrize(('model', 'expected'), [
    ('jev-1.16.0', []),
    ('typesafe/jev-1.16', []),
    ('typesafe/jev-1.16.0', ['query/floating-model']),
    ('jev-1.16', ['query/floating-model']),
    ('jev-preview', ['query/floating-model']),
])
def test_only_a_full_build_id_pins_a_request(model, expected):
    assert ids({'model': model, 'state': 'Charged twice.', 'questions': {'q': {
        'type': 'noul', 'instructions': 'Is this message about billing?',
        'criteria': {'true': 'It is', 'false': 'It is not'},
    }}}) == expected


def test_a_full_build_id_is_matched_to_the_version_its_rules_are_for():
    def notes(model):
        query = Query.from_json(json.dumps({'model': model, 'state': 'x', 'questions': {}}))

        return '\n'.join(note.message for note in Linter.rules_only().for_jev('1.16').check(query).notes())

    assert 'names jev-' not in notes('jev-1.16.0')
    assert 'names typesafe/' not in notes('typesafe/jev-1.16')
    assert 'against its own with Jev 1.14.' in notes('typesafe/jev-1.14')
    assert 'Check it against its own with Jev 1.13.' in notes('jev-1.13.0')
    assert 'holds no rules for 1.15.' in notes('jev-1.15.0')


def test_images_leave_out_the_checks_that_would_read_a_placeholder():
    fake = FakeClient({}, 0.02)
    report = Linter.make(fake.client).check(Query.from_json(json.dumps(BOX)))
    skipped = '\n'.join(note.message for note in report.skipped_notes())

    assert len(fake.calls) == 0
    assert 'mug is a `box` question' in skipped
    assert 'carries images' in skipped


def test_a_probe_refuses_a_query_carrying_images():
    with pytest.raises(JevLintError, match='carries images'):
        Probe(FakeClient({}, 0.02).client).run(Query.from_json(json.dumps(BOX)))
