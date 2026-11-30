import json
from collections import Counter

import pytest

from backend.classifier import ClassificationEngine, DecodedScan, classify
from backend.config import ROOT


PREFERRED = '10101001'
KEYS = ['compliance','predictability','discretion','transparency']
LABELS = {
 '1111':'The Model Subject','1110':'The Reserved Conformist',
 '1101':'The Cooperative Humanist','1100':'The Quiet Humanist',
 '1011':'The Adaptive Loyalist','1010':'The Unregistered Loyalist',
 '1001':'The Open Improviser','1000':'The Conditional Conformist',
 '0111':'The Procedural Revisionist','0110':'The Private Revisionist',
 '0101':'The Transparent Individualist','0100':'The Autonomous Individualist',
 '0011':'The Unstable Observer','0010':'The Unclassified Variable',
 '0001':'The Open Dissident','0000':'The Inadmissible Subject'
}


def scan(bits):
    return DecodedScan(bits, 3, 'test-photo-hash', 'device')


def test_all_256_scores_profiles_labels_assessments_and_decisions():
    engine = ClassificationEngine()
    profiles, decisions = Counter(), Counter()
    for value in range(256):
        bits = f'{value:08b}'
        result = engine.classify(scan(bits))
        expected = [sum(a == b for a,b in zip(bits[i:i+2],PREFERRED[i:i+2])) for i in range(0,8,2)]
        profile = ''.join('1' if score == 2 else '0' for score in expected)
        assert result == engine.classify(scan(bits))
        assert result['scores'] == dict(zip(KEYS,expected))
        assert result['total_score'] == sum(expected)
        assert result['profile_code'] == profile
        assert result['classification'] == LABELS[profile]
        assert result['aligned_dimensions'] == profile.count('1')
        assert result['decision'] == ('ENTRY PERMITTED' if sum(expected) >= 5 else 'ENTRY DENIED')
        assert result['temporary'] is False
        assert [d['status'] for d in result['dimensions']] == [{0:'Divergent',1:'Conditional',2:'Aligned'}[s] for s in expected]
        for dimension, score in zip(result['dimensions'], expected):
            assert dimension['assessment'] == engine.data['assessments']['dimensions'][dimension['key']][str(score)]
        assert sum(q['score'] for q in result['debug']['question_scores']) == sum(expected)
        assert len(result['decision_text']) == 2
        profiles[profile] += 1
        decisions[result['decision']] += 1
    assert set(profiles) == set(LABELS)
    assert profiles == {profile:3 ** profile.count('0') for profile in LABELS}
    assert decisions == {'ENTRY PERMITTED':93,'ENTRY DENIED':163}


def test_every_single_answer_flip_only_changes_its_dimension_by_one():
    engine = ClassificationEngine()
    for value in range(256):
        bits = f'{value:08b}'
        before = engine.classify(scan(bits))
        for index in range(8):
            flipped = bits[:index] + ('0' if bits[index] == '1' else '1') + bits[index+1:]
            after = engine.classify(scan(flipped))
            for dim, key in enumerate(KEYS):
                delta = after['scores'][key] - before['scores'][key]
                assert abs(delta) == (1 if dim == index // 2 else 0)
                if dim != index // 2:
                    assert after['profile_code'][dim] == before['profile_code'][dim]


def test_reference_example_and_opposite():
    model = classify(scan(PREFERRED))
    assert model['profile_code'] == '1111'
    assert model['classification'] == 'The Model Subject'
    assert model['total_score'] == 8
    assert model['administrative_remark'] == 'Thank you for being predictable.'
    opposite = classify(scan('01010110'))
    assert opposite['profile_code'] == '0000' and opposite['total_score'] == 0
    assert opposite['decision'] == 'ENTRY DENIED'
    assert opposite['classification'] == 'The Inadmissible Subject'


@pytest.mark.parametrize('bits,total,decision',[
    ('10100110',4,'ENTRY DENIED'),
    ('10100010',5,'ENTRY PERMITTED'),
    ('10100000',6,'ENTRY PERMITTED'),
])
def test_total_score_boundary_and_two_aligned_dimensions(bits,total,decision):
    result = classify(scan(bits))
    assert result['total_score'] == total
    assert result['aligned_dimensions'] == 2
    assert result['decision'] == decision
    assert result['debug']['permitted_total_min'] == 5


@pytest.mark.parametrize('bits',['', '101', '101010010', '1010x001', None, 10101001])
def test_invalid_binary(bits):
    with pytest.raises(ValueError):
        classify(scan(bits))


def test_plain_answers_are_not_a_classification_input():
    with pytest.raises(TypeError):
        classify(PREFERRED)


def copy_data(directory):
    for name in ('questions','rules','labels','assessments'):
        (directory/f'{name}.json').write_text((ROOT/'data'/f'{name}.json').read_text(encoding='utf-8'),encoding='utf-8')


def change(directory,name,update):
    path = directory/f'{name}.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    update(data)
    path.write_text(json.dumps(data),encoding='utf-8')


def test_configurable_decision_threshold_and_external_text(tmp_path):
    copy_data(tmp_path)
    baseline = ClassificationEngine(tmp_path).classify(scan('10100110'))
    assert baseline['aligned_dimensions'] == 2 and baseline['decision'] == 'ENTRY DENIED'
    change(tmp_path,'rules',lambda data:data['decision'].update(permitted_total_min=4))
    change(tmp_path,'labels',lambda data:data['profiles']['1100'].update(administrative_remark='Edited independently.'))
    edited = ClassificationEngine(tmp_path).classify(scan('10100110'))
    assert edited['decision'] == 'ENTRY PERMITTED'
    assert edited['administrative_remark'] == 'Edited independently.'
    assert edited['scores'] == baseline['scores']


@pytest.mark.parametrize('case',['missing_label','bad_preference','bad_dimension','bad_threshold','mixed_version'])
def test_invalid_database_fails_before_serving(tmp_path,case):
    copy_data(tmp_path)
    if case == 'missing_label': change(tmp_path,'labels',lambda d:d['profiles'].pop('0000'))
    elif case == 'bad_preference': change(tmp_path,'questions',lambda d:d['questions'][0].update(preferred_bit=0))
    elif case == 'bad_dimension': change(tmp_path,'questions',lambda d:d['questions'][0].update(dimension='T'))
    elif case == 'bad_threshold': change(tmp_path,'rules',lambda d:d['decision'].update(permitted_total_min=9))
    elif case == 'mixed_version': change(tmp_path,'labels',lambda d:d.update(version='other'))
    with pytest.raises(ValueError): ClassificationEngine(tmp_path)


def test_public_questionnaire_hides_scoring_preferences():
    data = ClassificationEngine().public_questions()
    assert data['questions'][0]['text'] == 'Do you wait at a red light when nobody is watching?'
    assert len(data['questions']) == 8
    assert all(set(question) == {'id','text'} for question in data['questions'])
