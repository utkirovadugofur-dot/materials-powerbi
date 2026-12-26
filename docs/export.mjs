// В ссылке из DAX используются целые числа. Все строки создаются локально.
export function parsePrices(fragment) {
  if (fragment.length > 4096 || !fragment.startsWith('#v1_')) throw Error('Неверная ссылка');
  const seen = new Set();
  const rows = fragment.slice(4).split('_').map(line => {
    if (!/^[ap]\d{5}(?:\.-?\d{1,10}){8}$/.test(line)) throw Error('Неполная запись');
    const [date, price, open, low, high, change, percent, active, minutes] =
      line.slice(1).split('.').map(Number);
    const key = line.slice(0,6);
    if (seen.has(key) || date < 36526 || !(low > 0 && low <= price && price <= high &&
        low <= open && open <= high) || ![0,1].includes(active) || minutes < 0 ||
        change >= price || Math.abs(change / (price-change) * 10000 - percent) > 2.01)
      throw Error('Проверьте исходные значения');
    seen.add(key);
    const aluminium = line.startsWith('a');
    return [date, aluminium ? 'Алюминий' : 'ПВХ', aluminium ? 'MAL3' : 'DPVc1',
      aluminium ? 'USD' : 'CNY', price/100, change/100, percent/10000,
      open/100, low/100, high/100, active ? 'Торгуется' : 'Архив', 43831 + minutes/1440];
  });
  if (!rows.some(r => r[2] === 'MAL3') || !rows.some(r => r[2] === 'DPVc1') || rows.length > 60)
    throw Error('Нужны данные по обоим материалам');
  return rows.sort((a,b) => b[0]-a[0]);
}

// Excel принимает ZIP без сжатия. В архиве только XML из пустого шаблона и
// проверенные числа. Для небольшой таблицы внешняя библиотека не требуется.
function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit=0; bit<8; ++bit) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function zip(files) {
  const encode = text => new TextEncoder().encode(text);
  const u16 = n => [n & 255, n >>> 8 & 255];
  const u32 = n => [...u16(n), ...u16(n >>> 16)];
  const body = [], central = [];
  let offset=0, size=0;
  for (const [name,xml] of Object.entries(files)) {
    const data = encode(xml), file = encode(name);
    const header = [...u16(20),...u16(0x800),...u16(0),...u16(0),...u16(33),
      ...u32(crc32(data)),...u32(data.length),...u32(data.length),...u16(file.length),...u16(0)];
    const local = Uint8Array.from([...u32(0x04034b50),...header,...file]);
    const record = Uint8Array.from([...u32(0x02014b50),...u16(20),...header,
      ...u16(0),...u16(0),...u16(0),...u32(0),...u32(offset),...file]);
    body.push(local,data);
    central.push(record);
    offset += local.length + data.length;
    size += record.length;
  }
  const tail = Uint8Array.from([...u32(0x06054b50),...u16(0),...u16(0),...u16(central.length),
    ...u16(central.length),...u32(size),...u32(offset),...u16(0)]);
  return new Blob([...body,...central,tail],
    {type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
}

export function workbook(rows,template) {
  const xmlRows = rows.map((values,i) => {
    const n = i + 7;
    const cells = values.map((value,col) => {
      const ref = String.fromCharCode(65+col)+n;
      const style = template.styles[i%2][col];
      const type = typeof value === 'number' ? 'n' : 'str';
      return '<x:c r="'+ref+'" s="'+style+'" t="'+type+'"><x:v>'+value+'</x:v></x:c>';
    }).join('');
    return '<x:row r="'+n+'" ht="20" customHeight="1">'+cells+'</x:row>';
  }).join('');
  const files = {};
  for (const [name,xml] of Object.entries(template.files))
    files[name] = xml.replaceAll('{{last}}',rows.length+6).replace('{{rows}}',xmlRows);
  return zip(files);
}
