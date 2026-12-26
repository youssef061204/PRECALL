/** BERT WordPiece, uncased. Must give exactly the ids Python gives: tests compare thousands of real texts. */

const CONTROL = /[\p{Cc}\p{Cf}\p{Co}\p{Cn}]/u;
const PUNCTUATION = /[\p{P}]/u;
const CJK = /[\u4E00-\u9FFF\u3400-\u4DBF\uF900-\uFAFF\u{20000}-\u{2A6DF}\u{2A700}-\u{2CEAF}\u{2F800}-\u{2FA1F}]/u;

function isPunctuation(ch: string): boolean {
  const c = ch.codePointAt(0)!;
  return (c >= 33 && c <= 47) || (c >= 58 && c <= 64) || (c >= 91 && c <= 96) || (c >= 123 && c <= 126) || PUNCTUATION.test(ch);
}

export class Tokenizer {
  private readonly ids = new Map<string, number>();
  private readonly cls: number;
  private readonly sep: number;
  private readonly unk: number;

  constructor(vocabulary: string) {
    vocabulary.replace(/\r/g, '').split('\n').forEach((word, i) => { if (word) this.ids.set(word, i); });
    this.cls = this.ids.get('[CLS]')!;
    this.sep = this.ids.get('[SEP]')!;
    this.unk = this.ids.get('[UNK]')!;
  }

  private words(text: string): string[] {
    let spaced = '';
    for (const ch of text) {
      if (ch === '\t' || ch === '\n' || ch === '\r' || /\p{Zs}/u.test(ch)) spaced += ' ';
      else if (ch === '\0' || ch === '\uFFFD' || CONTROL.test(ch)) continue;
      else if (CJK.test(ch)) spaced += ` ${ch} `;
      else spaced += ch;
    }
    const plain = spaced.normalize('NFD').replace(/\p{Mn}/gu, '').toLowerCase();
    let out = '';
    for (const ch of plain) out += isPunctuation(ch) ? ` ${ch} ` : ch;
    return out.split(' ').filter(Boolean);
  }

  encode(text: string, max = 64): number[] {
    const out = [this.cls];
    for (const word of this.words(text)) {
      const letters = [...word];
      if (letters.length > 100) { out.push(this.unk); continue; }
      const pieces: number[] = [];
      let start = 0;
      while (start < letters.length) {
        let end = letters.length, id: number | undefined;
        for (; end > start; end--) {
          id = this.ids.get((start ? '##' : '') + letters.slice(start, end).join(''));
          if (id !== undefined) break;
        }
        if (id === undefined) { pieces.length = 0; pieces.push(this.unk); break; }
        pieces.push(id);
        start = end;
      }
      out.push(...pieces);
      if (out.length >= max - 1) break;
    }
    out.length = Math.min(out.length, max - 1);
    out.push(this.sep);
    return out;
  }
}
