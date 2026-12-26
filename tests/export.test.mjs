import {strict as assert} from 'node:assert';
import {readFile} from 'node:fs/promises';
import {test} from 'node:test';
import {parsePrices, workbook} from '../docs/export.mjs';

const one = 'a45002.10100.10000.9800.10200.100.100.1.1686240';
const two = 'p45001.9900.10000.9800.10200.-100.-100.0.1686240';
const url = '#v1_'+one+'_'+two;
test('Даты, валюта, архив и проценты', () => {
  const rows = parsePrices(url);
  assert.equal(rows[0][0],45002);
  assert.equal(rows[0][3],'USD');
  assert.equal(rows[1][3],'CNY');
  assert.equal(rows[1][6],-0.01);
  assert.equal(rows[1][10],'Архив');
});
test('Неверная ссылка, пропуски и повторы', () => {
  for (const invalid of ['', '#v1_'+one, url+'_'+one, url+'=1', url.replace('10100','11100')])
    assert.throws(()=>parsePrices(invalid));
});
test('Книга Excel содержит полный диапазон строк', async () => {
  const template = JSON.parse(await readFile(new URL('../docs/template.json',import.meta.url)));
  const xlsx = workbook(parsePrices(url),template);
  const text = await xlsx.text();
  assert.ok(text.startsWith('PK'));
  assert.ok(text.includes('A6:L8'));
  assert.ok(text.includes('xl/worksheets/sheet1.xml'));
  assert.ok(!text.includes('{{'));
});
