export class Questionnaire {
  constructor(questions) {
    if (!Array.isArray(questions) || questions.length !== 8) throw new Error('The assessment requires eight questions.');
    this.questions = questions;
    this.answers = [];
  }
  get complete() { return this.answers.length === this.questions.length; }
  get current() { return this.questions[this.answers.length]; }
  get index() { return this.answers.length; }
  get bits() { return this.complete ? this.answers.join('') : null; }
  answer(bit) {
    if (this.complete || !['0', '1'].includes(bit)) throw new Error('Invalid assessment response.');
    this.answers.push(bit);
  }
  previous() { if (this.answers.length) this.answers.pop(); }
  reset() { this.answers = []; }
}
