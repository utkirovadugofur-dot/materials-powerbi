import {parsePrices, workbook} from './export.mjs';
const get = id => document.getElementById(id);
const date = serial => new Date(Math.round(serial-25569)*86400000).toLocaleDateString('ru-RU',{timeZone:'UTC'});
const number = value => value.toLocaleString('ru-RU',{minimumFractionDigits:2, maximumFractionDigits:2});
async function render() {
  if (!location.hash) return;
  try {
    const rows = parsePrices(location.hash);
    const response = await fetch('./template.json');
    if (!response.ok) throw Error('Нет шаблона Excel');
    const file = workbook(rows,await response.json());
    get('start').hidden = true;
    get('export').hidden = false;
    for (const ticker of ['MAL3','DPVc1']) {
      const r = rows.find(row => row[2] === ticker);
      const article = document.createElement('article');
      const title = document.createElement('h2');
      const value = document.createElement('strong');
      const detail = document.createElement('small');
      title.textContent = r[1] + ' · ' + r[2];
      value.textContent = number(r[4]) + ' ' + r[3] + '/т';
      detail.textContent = date(r[0]) + '  ·  ' + (r[10] === 'Архив' ? 'Архивная цена' : 'Последняя цена');
      article.append(title,value,detail);
      get('prices').append(article);
    }
    get('count').textContent = 'Строк в таблице — ' + rows.length;
    get('download').href = URL.createObjectURL(file);
    get('download').click();
    window.addEventListener('pagehide',() => URL.revokeObjectURL(get('download').href),{once:true});
  } catch (error) {
    get('status').textContent = 'Не удалось собрать файл. Обновите отчёт и снова нажмите «Скачать Excel». ' + error.message;
  }
}
window.addEventListener('hashchange',() => location.reload());
render();
