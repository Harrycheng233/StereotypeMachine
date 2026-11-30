"""FORM BE–08：JSON 驱动的确定性分类；正式入口仅接受照片解码记录。"""
import copy
import json
from dataclasses import dataclass
from pathlib import Path

from .config import ROOT
from .optical import validate_bits


@dataclass(frozen=True)
class DecodedScan:
    bits: str
    revision: int
    photo_sha256: str
    mode: str


class ClassificationEngine:
    def __init__(self, data_dir=None):
        directory = Path(data_dir) if data_dir else ROOT / 'data'
        self.data = {name: json.loads((directory / f'{name}.json').read_text(encoding='utf-8'))
                     for name in ('questions', 'rules', 'labels', 'assessments')}
        self._validate()
        self.questions = {q['id']: q for q in self.data['questions']['questions']}
        self.rules = self.data['rules']
        self.assessments = self.data['assessments']

    def _validate(self):
        try:
            qdata, rules, labels, assessments = (self.data[n] for n in ('questions','rules','labels','assessments'))
            if len({d['version'] for d in self.data.values()}) != 1:
                raise ValueError('四个数据库版本必须一致')
            questions, dimensions = qdata['questions'], rules['dimensions']
            ids = [q['id'] for q in questions]
            if len(ids) != 8 or len(set(ids)) != 8 or rules['question_order'] != ids:
                raise ValueError('问卷必须包含八个唯一问题，并与规则顺序一致')
            if [d['id'] for d in dimensions] != ['C','P','D','T']:
                raise ValueError('维度顺序必须是 C/P/D/T')
            keys = [d['key'] for d in dimensions]
            if len(set(keys)) != 4:
                raise ValueError('维度 key 必须唯一')
            if (type(rules['score_match']) is not int or rules['score_match'] != 1 or
                type(rules['score_mismatch']) is not int or rules['score_mismatch'] != 0 or
                type(rules['profile_aligned_score']) is not int or rules['profile_aligned_score'] != 2):
                raise ValueError('FORM BE–08 要求匹配得 1 分、不匹配 0 分、维度 2 分达标')
            threshold = rules['decision']['permitted_total_min']
            if type(threshold) is not int or not 0 <= threshold <= 8:
                raise ValueError('允许入境总分阈值必须为 0–8 的整数')
            for question in questions:
                if (type(question['preferred_bit']) is not int or question['preferred_bit'] not in (0,1)
                    or question['preferred_answer'] != ('Yes' if question['preferred_bit'] else 'No')
                    or question['dimension'] not in {'C','P','D','T'} or not question['text'].strip()):
                    raise ValueError('问题维度、文本或偏好答案无效')
            for dimension in dimensions:
                if sum(q['dimension'] == dimension['id'] for q in questions) != 2:
                    raise ValueError('每个维度必须恰好对应两个问题')
                texts = assessments['dimensions'][dimension['key']]
                if set(texts) != {'0','1','2'} or any(not text.strip() for text in texts.values()):
                    raise ValueError('每维必须提供 0/1/2 三种评价')
            if set(labels['profiles']) != {f'{v:04b}' for v in range(16)}:
                raise ValueError('必须包含完整的 16 种 Profile')
            for label in labels['profiles'].values():
                for field in ('classification','behavioral_description','administrative_remark'):
                    if not isinstance(label[field],str) or not label[field].strip():
                        raise ValueError('标签、描述或行政通知不能为空')
            for score in ('0','1','2'):
                for field in ('status','interpretation'):
                    if not assessments['statuses'][score][field].strip():
                        raise ValueError('缺少维度状态')
            for key, name in [('permitted','ENTRY PERMITTED'),('denied','ENTRY DENIED')]:
                item = assessments['decisions'][key]
                if item['decision'] != name or len(item['text']) != 2 or any(not t.strip() for t in item['text']):
                    raise ValueError('必须提供允许/拒绝两种判决及各两段文本')
            for field in ('institution','assessment_name','document_code','notice'):
                if not qdata[field].strip():
                    raise ValueError('缺少机构元数据')
            if not qdata['introduction'] or any(not p.strip() for p in qdata['introduction']):
                raise ValueError('缺少问卷介绍')
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError('分类 JSON 结构无效或缺少字段') from exc

    def public_questions(self):
        value = self.data['questions']
        return {**{k: copy.deepcopy(value[k]) for k in ('version','temporary','institution',
                 'assessment_name','document_code','introduction','notice')},
                'questions': [dict(id=q['id'], text=q['text']) for q in value['questions']]}

    def debug_config(self):
        return copy.deepcopy(self.data)

    def classify(self, scan: DecodedScan):
        if not isinstance(scan, DecodedScan):
            raise TypeError('分类入口需要照片解码记录')
        validate_bits(scan.bits)
        if scan.mode not in {'mock','device'}:
            raise ValueError('未知扫描来源')
        scores = {d['key']: 0 for d in self.rules['dimensions']}
        trace = []
        for bit, qid in zip(scan.bits, self.rules['question_order']):
            q = self.questions[qid]
            matched = int(bit) == q['preferred_bit']
            score = self.rules['score_match'] if matched else self.rules['score_mismatch']
            dimension = next(d for d in self.rules['dimensions'] if d['id'] == q['dimension'])
            scores[dimension['key']] += score
            trace.append(dict(question_id=qid, question=q['text'], dimension=q['dimension'],
                              decoded_bit=int(bit), decoded_answer='Yes' if bit == '1' else 'No',
                              preferred_answer=q['preferred_answer'], matched=matched, score=score))
        dimensions, profile = [], ''
        for dimension in self.rules['dimensions']:
            score = scores[dimension['key']]
            profile_bit = int(score == self.rules['profile_aligned_score'])
            profile += str(profile_bit)
            dimensions.append({**dimension, 'score':score, 'max_score':2, 'profile_bit':profile_bit,
                **self.assessments['statuses'][str(score)],
                'assessment':self.assessments['dimensions'][dimension['key']][str(score)]})
        aligned = profile.count('1')
        total = sum(scores.values())
        permitted = total >= self.rules['decision']['permitted_total_min']
        decision = self.assessments['decisions']['permitted' if permitted else 'denied']
        label = self.data['labels']['profiles'][profile]
        metadata = self.data['questions']
        return dict(binary=scan.bits, profile_code=profile, scores=scores, dimensions=dimensions,
                    aligned_dimensions=aligned, total_score=total,
                    **label, decision=decision['decision'], decision_text=list(decision['text']),
                    administrative_assessment=[d['assessment'] for d in dimensions],
                    institution=metadata['institution'], assessment_name=metadata['assessment_name'],
                    document_code=metadata['document_code'], disclaimer=metadata['notice'],
                    rules_version=self.rules['version'], temporary=False,
                    debug=dict(question_scores=trace, profile_order=[d['id'] for d in dimensions],
                               profile_aligned_score=self.rules['profile_aligned_score'],
                               permitted_total_min=self.rules['decision']['permitted_total_min'],
                               decision_basis=f"Total score {total}/8 >= {self.rules['decision']['permitted_total_min']}"),
                    source=dict(mode=scan.mode, revision=scan.revision, photo_sha256=scan.photo_sha256))


def classify(scan: DecodedScan):
    return ClassificationEngine().classify(scan)
