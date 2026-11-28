/** @OnlyCurrentDoc  Limits access to this one spreadsheet (scope spreadsheets.currentonly). */
/**
 * Hiring Radar -> Google Sheet sync and dashboard (design §17).
 *
 * Install: paste into the sheet's Extensions -> Apps Script, set SECRET, run `buildDashboard` once
 * (it also runs `setup`), then Deploy -> New deployment -> Web app (Execute as: Me, Who has access:
 * Anyone). Put the web app URL and SECRET in the repo's SHEET_WEBHOOK_URL / SHEET_SECRET secrets.
 * After editing this script later, use Deploy -> Manage deployments -> edit -> New version, which
 * keeps the same URL.
 *
 * The daily run POSTs every open match. New jobs are appended with Status "new". For jobs already in
 * the sheet, Last seen/score/pay are refreshed and your Status and Notes are never touched. Jobs that
 * stop appearing get a Closed date, which clears if they come back. The reply lists the keys you
 * marked so the Telegram digest skips them. Changing a Status stamps Status date (onEdit).
 */
const SECRET = 'CHANGE_ME';
const DATA_TAB = 'Matches';
const DASH_TAB = 'Dashboard';
// New columns go at the end so rows written by older versions keep their positions.
const HEADERS = ['Status', 'First seen', 'Segment', 'Score', 'Title', 'Company', 'Location', 'Pay', 'Why',
                 'Link', 'Notes', 'Last seen', 'Closed', 'Key', 'Status date', 'URL', 'Skills'];
const HIDDEN = ['Key', 'URL', 'Skills'];
const DATE_COLS = ['First seen', 'Last seen', 'Closed', 'Status date'];
const STATUSES = ['new', 'interested', 'applied', 'interviewing', 'offer', 'rejected', 'not interested'];
// Statuses that mean "don't put this in the Telegram digest again".
const SUPPRESS = ['interested', 'applied', 'interviewing', 'offer', 'rejected', 'not interested'];
const COL = Object.fromEntries(HEADERS.map((h, i) => [h, i]));
const FOLLOW_UP_DAYS = 10;
// Dates are written in the sheet's own time zone, pinned here; a mismatch with the script's zone
// shifted script-written dates back a day (2026-11-28) and broke the per-day counts.
const TIME_ZONE = 'Asia/Kolkata';
// Skills-in-demand panel: label and RE2 regex over the Skills column (the matcher's skill words).
const SKILLS = [
  ['Python', '\\bpython\\b'], ['Java', '\\bjava\\b'], ['Spring / Spring Boot', '\\bspring\\b'],
  ['Hibernate / JPA', '\\b(hibernate|jpa)\\b'], ['SQL', '\\bsql\\b'], ['Postgres', '\\bpostgres'],
  ['DuckDB', 'duckdb'], ['Airflow', 'airflow'], ['dbt', '\\bdbt\\b'], ['Spark', '\\bspark\\b'],
  ['Kafka', 'kafka'], ['Scraping / Playwright / Selenium', 'scraping|playwright|selenium'],
  ['FastAPI', 'fastapi'], ['Django', 'django'], ['Pandas', 'pandas'], ['ETL', '\\betl\\b'],
  ['APIs', '\\bapi\\b'], ['AWS', '\\baws\\b'], ['GCP', '\\bgcp\\b'], ['Docker', 'docker'],
  ['GitHub Actions', 'github actions'], ['LLM', '\\bllm\\b'], ['RAG', '\\brag\\b'], ['LangChain', 'langchain'],
];

function letter_(h) { return String.fromCharCode(65 + COL[h]); }

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(DATA_TAB);
  if (!sh) {
    sh = ss.getSheets().find(s => s.getName() !== DASH_TAB) || ss.getSheets()[0];
    sh.setName(DATA_TAB);
  }
  return sh;
}

// Job titles come from the open web: never let one start a formula.
function safe_(v) {
  const s = v == null ? '' : String(v);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function link_(url) {
  return url ? '=HYPERLINK("' + String(url).replace(/"/g, '%22') + '","open")' : '';
}

function toDate_(v) {
  if (v instanceof Date || v === '' || v == null) return v;
  const s = String(v);
  return /^\d{4}-\d{2}-\d{2}$/.test(s) ? Utilities.parseDate(s, TIME_ZONE, 'yyyy-MM-dd') : v;
}

function statusRule_() {
  return SpreadsheetApp.newDataValidation().requireValueInList(STATUSES, true).setAllowInvalid(false).build();
}

function setup() {
  SpreadsheetApp.getActiveSpreadsheet().setSpreadsheetTimeZone(TIME_ZONE);
  const sh = sheet_();
  if (sh.getMaxColumns() < HEADERS.length) sh.insertColumnsAfter(sh.getMaxColumns(), HEADERS.length - sh.getMaxColumns());
  sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold').setBackground('#e8eaed');
  sh.setFrozenRows(1);
  sh.setFrozenColumns(1);
  sh.getRange(2, COL['Status'] + 1, sh.getMaxRows() - 1, 1).setDataValidation(statusRule_());
  DATE_COLS.forEach(h => {
    const range = sh.getRange(2, COL[h] + 1, sh.getMaxRows() - 1, 1);
    range.setValues(range.getValues().map(([v]) => [toDate_(v)]));  // older rows may hold text dates
    range.setNumberFormat('yyyy-mm-dd');
  });
  // Status date was added later: start it at First seen for rows that predate it.
  if (sh.getLastRow() > 1) {
    const n = sh.getLastRow() - 1;
    const first = sh.getRange(2, COL['First seen'] + 1, n, 1).getValues();
    const sd = sh.getRange(2, COL['Status date'] + 1, n, 1);
    sd.setValues(sd.getValues().map(([v], i) => [v || first[i][0]]));
  }
  const widths = {Status: 110, 'First seen': 90, Segment: 100, Score: 55, Title: 320, Company: 150, Location: 200,
                  Pay: 100, Why: 280, Link: 55, Notes: 220, 'Last seen': 90, Closed: 90, 'Status date': 95};
  Object.entries(widths).forEach(([h, w]) => sh.setColumnWidth(COL[h] + 1, w));
  HIDDEN.forEach(h => sh.hideColumns(COL[h] + 1));
  const all = sh.getRange(2, 1, sh.getMaxRows() - 1, HEADERS.length);
  sh.setConditionalFormatRules([
    SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=$' + letter_('Closed') + '2<>""')
      .setFontColor('#9aa0a6').setRanges([all]).build(),
  ]);
  if (sh.getFilter()) sh.getFilter().remove();
  sh.getRange(1, 1, Math.max(sh.getLastRow(), 2), HEADERS.length).createFilter();
}

// Simple trigger: changing Status (by hand) stamps Status date, which drives the follow-ups panel.
// Script writes (the daily sync) don't fire it.
function onEdit(e) {
  const sh = e.range.getSheet();
  if (sh.getName() !== DATA_TAB) return;
  const sc = COL['Status'] + 1;
  if (sc < e.range.getColumn() || sc > e.range.getColumn() + e.range.getNumColumns() - 1) return;
  const r0 = Math.max(2, e.range.getRow());
  const r1 = e.range.getRow() + e.range.getNumRows() - 1;
  if (r1 < r0) return;
  const today = toDate_(Utilities.formatDate(new Date(), TIME_ZONE, 'yyyy-MM-dd'));
  sh.getRange(r0, COL['Status date'] + 1, r1 - r0 + 1, 1).setValues(Array.from({length: r1 - r0 + 1}, () => [today]));
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const body = JSON.parse(e.postData.contents);
    if (SECRET === 'CHANGE_ME' || body.secret !== SECRET) return json_({ok: false, error: 'unauthorized'});
    return json_(sync_(body.run_date, body.rows || []));
  } finally {
    lock.releaseLock();
  }
}

function sync_(runDate, rows) {
  const sh = sheet_();
  const width = HEADERS.length;
  if (sh.getMaxColumns() < width) sh.insertColumnsAfter(sh.getMaxColumns(), width - sh.getMaxColumns());
  const last = sh.getLastRow();
  const data = last > 1 ? sh.getRange(2, 1, last - 1, width).getValues() : [];
  const day = toDate_(runDate);
  const index = {};
  data.forEach((r, i) => { if (r[COL['Key']]) index[r[COL['Key']]] = i; });
  const seen = {};
  const added = [];
  let updated = 0;
  rows.forEach(m => {
    seen[m.key] = true;
    const i = index[m.key];
    if (i === undefined) {
      const r = new Array(width).fill('');
      r[COL['Status']] = 'new';
      r[COL['First seen']] = day;
      r[COL['Status date']] = day;
      fill_(r, m, day);
      added.push(r);
    } else {
      fill_(data[i], m, day);
      data[i][COL['Closed']] = '';
      updated++;
    }
  });
  let closed = 0;
  data.forEach(r => {
    if (r[COL['Key']] && !seen[r[COL['Key']]] && !r[COL['Closed']]) { r[COL['Closed']] = day; closed++; }
    DATE_COLS.forEach(h => { r[COL[h]] = toDate_(r[COL[h]]); });  // rows from older versions held text dates
    if (r[COL['Key']] && !r[COL['Status date']]) r[COL['Status date']] = r[COL['First seen']];
  });
  if (data.length) {
    // Links are formulas: getValues returns their text, so restore the formula for untouched rows.
    const linkCol = COL['Link'];
    const formulas = sh.getRange(2, linkCol + 1, data.length, 1).getFormulas();
    data.forEach((r, i) => { r[linkCol] = r._url !== undefined ? link_(r._url) : (formulas[i][0] || r[linkCol]); });
    sh.getRange(2, 1, data.length, width).setValues(data.map(r => r.slice(0, width)));
  }
  if (added.length) {
    added.forEach(r => { r[COL['Link']] = link_(r._url); });
    const start = sh.getLastRow() + 1;
    const need = start + added.length - 1 - sh.getMaxRows();
    if (need > 0) sh.insertRowsAfter(sh.getMaxRows(), need);
    sh.getRange(start, 1, added.length, width).setValues(added.map(r => r.slice(0, width)));
    sh.getRange(start, COL['Status'] + 1, added.length, 1).setDataValidation(statusRule_());
    DATE_COLS.forEach(h => sh.getRange(start, COL[h] + 1, added.length, 1).setNumberFormat('yyyy-mm-dd'));
  }
  const all = data.concat(added);
  const suppress = all.filter(r => SUPPRESS.indexOf(String(r[COL['Status']])) >= 0).map(r => r[COL['Key']]);
  return {ok: true, added: added.length, updated: updated, closed: closed, suppress: suppress};
}

function fill_(r, m, day) {
  r[COL['Segment']] = safe_(m.segment);
  r[COL['Score']] = m.score;
  r[COL['Title']] = safe_(m.title);
  r[COL['Company']] = safe_(m.company);
  r[COL['Location']] = safe_(m.location);
  r[COL['Pay']] = safe_(m.pay);
  r[COL['Why']] = safe_(m.why);
  r[COL['Last seen']] = day;
  r[COL['Key']] = m.key;
  r[COL['URL']] = m.url || '';
  r[COL['Skills']] = safe_(m.skills || '');
  r._url = m.url;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// ------------------------------------------------------------------ dashboard

/** Builds (or rebuilds) the Dashboard tab. Everything on it is formulas, so it updates by itself. */
function buildDashboard() {
  setup();
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const old = ss.getSheetByName(DASH_TAB);
  if (old) ss.deleteSheet(old);
  const d = ss.insertSheet(DASH_TAB, 0);
  const M = DATA_TAB + '!';
  const c = h => M + '$' + letter_(h) + '$2:$' + letter_(h);  // whole data column, e.g. Matches!$A$2:$A
  const L = h => letter_(h);                                 // column letter inside QUERY strings
  const data = M + 'A2:' + String.fromCharCode(64 + HEADERS.length);
  const title = (cell, text) => d.getRange(cell).setValue(text).setFontWeight('bold').setFontSize(12);
  const head = (range, values) => d.getRange(range).setValues([values]).setFontWeight('bold').setBackground('#e8eaed');

  d.getRange('A1').setValue('Hiring Radar dashboard').setFontWeight('bold').setFontSize(16);
  d.getRange('A2').setValue('Live formulas over the Matches tab. Rebuild: run buildDashboard in Apps Script.')
    .setFontColor('#5f6368');
  [['A', 90], ['B', 330], ['C', 160], ['D', 110], ['E', 95], ['F', 260], ['G', 30]].forEach(([col, w]) =>
    d.setColumnWidth(col.charCodeAt(0) - 64, w));

  // 1. Action queue: best unreviewed open jobs.
  title('A4', '1. Action queue: top unreviewed open jobs');
  head('A5:F5', ['Score', 'Title', 'Company', 'Segment', 'Pay', 'Link']);
  d.getRange('A6').setFormula(
    `=IFERROR(QUERY(${data}, "select ${L('Score')}, ${L('Title')}, ${L('Company')}, ${L('Segment')}, ${L('Pay')}, ` +
    `${L('URL')} where ${L('Status')} = 'new' and ${L('Closed')} is null order by ${L('Score')} desc limit 15", 0),` +
    ` "Nothing new to review")`);

  // 3. Follow-ups: applied/interviewing with no change for FOLLOW_UP_DAYS, or the job has closed.
  title('A23', `3. Follow-ups due: applied/interviewing, no change in ${FOLLOW_UP_DAYS}+ days or job closed`);
  head('A24:F24', ['Status', 'Title', 'Company', 'Since', 'Closed', 'Link']);
  d.getRange('A25').setFormula(
    `=IFERROR(QUERY(${data}, "select ${L('Status')}, ${L('Title')}, ${L('Company')}, ${L('Status date')}, ` +
    `${L('Closed')}, ${L('URL')} where (${L('Status')} = 'applied' or ${L('Status')} = 'interviewing') and ` +
    `(${L('Status date')} < date '"&TEXT(TODAY()-${FOLLOW_UP_DAYS},"yyyy-mm-dd")&"' or ${L('Closed')} is not null) ` +
    `order by ${L('Status date')} asc limit 20", 0), "No follow-ups due")`);
  d.getRange('D25:E45').setNumberFormat('yyyy-mm-dd');

  // 2. Funnel: where applications leak.
  const st = c('Status');
  title('I4', '2. Application funnel');
  head('I5:K5', ['Stage', 'Jobs', 'Conversion']);
  d.getRange('I6:J11').setValues([
    ['To review (open)', `=COUNTIFS(${st},"new",${c('Closed')},"")`],
    ['Reviewed', `=COUNTIFS(${st},"<>new",${st},"<>")`],
    ['Applied', `=SUM(COUNTIF(${st},{"applied","interviewing","offer","rejected"}))`],
    ['Interviews', `=SUM(COUNTIF(${st},{"interviewing","offer"}))`],
    ['Offers', `=COUNTIF(${st},"offer")`],
    ['Not interested', `=COUNTIF(${st},"not interested")`],
  ]);
  d.getRange('K8:K10').setFormulas([['=IF(J7=0,"",J8/J7)'], ['=IF(J8=0,"",J9/J8)'], ['=IF(J9=0,"",J10/J9)']])
    .setNumberFormat('0%');
  d.getRange('L8:L10').setValues([['of reviewed'], ['of applied'], ['of interviews']]).setFontColor('#5f6368');
  d.setColumnWidth(9, 130);
  d.insertChart(d.newChart().setChartType(Charts.ChartType.BAR).addRange(d.getRange('I7:J10'))
    .setPosition(13, 9, 0, 0).setOption('title', 'Reviewed → applied → interviews → offers')
    .setOption('legend', {position: 'none'}).setOption('width', 460).setOption('height', 230).build());

  // 4. Skills in demand among open matches (raw counts in hidden columns, sorted copy shown).
  title('I27', '4. Your skills: how many open matches ask for each');
  head('I28:J28', ['Skill', 'Open matches']);
  const raw0 = 6;  // hidden helper table at S6:U
  d.getRange(raw0, 19, SKILLS.length, 3).setValues(SKILLS.map(([label, re], i) => [label,
    `=SUMPRODUCT(REGEXMATCH(${c('Skills')}&"", U${raw0 + i})*(${c('Closed')}="")*(${c('Key')}<>""))`, re]));
  d.getRange('I29').setFormula(`=SORT(S${raw0}:T${raw0 + SKILLS.length - 1}, 2, FALSE)`);
  d.hideColumns(19, 3);
  d.insertChart(d.newChart().setChartType(Charts.ChartType.BAR)
    .addRange(d.getRange(`I29:J${28 + SKILLS.length}`)).setPosition(27, 12, 0, 0)
    .setOption('title', 'Skills in open matches').setOption('legend', {position: 'none'})
    .setOption('width', 460).setOption('height', 520).build());

  // 6. New matches per day by segment, last 30 days.
  title('A50', '6. New matches per day (first seen), last 30 days');
  const segs = ['india', 'remote-global', 'gig'];
  head('A51:D51', ['Date'].concat(segs));
  d.getRange('A52').setFormula('=SEQUENCE(30, 1, TODAY()-29)');
  d.getRange('A52:A81').setNumberFormat('dd mmm');
  const rows = [];
  for (let i = 0; i < 30; i++) {
    const r = 52 + i;
    rows.push(segs.map((_, j) => {
      const col = String.fromCharCode(66 + j);
      return `=COUNTIFS(${c('First seen')},$A${r},${c('Segment')},${col}$51)`;
    }));
  }
  d.getRange('B52:D81').setFormulas(rows);
  d.insertChart(d.newChart().setChartType(Charts.ChartType.LINE).addRange(d.getRange('A51:D81'))
    .setNumHeaders(1).setPosition(50, 6, 0, 0).setOption('title', 'New matches per day')
    .setOption('width', 620).setOption('height', 300).build());

  d.setFrozenRows(2);
  ss.setActiveSheet(d);
}
