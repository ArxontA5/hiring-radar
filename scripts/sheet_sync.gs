/** @OnlyCurrentDoc  Limits access to this one spreadsheet (scope spreadsheets.currentonly). */
/**
 * Hiring Radar -> Google Sheet sync and dashboard (design §17).
 *
 * Install: paste into the sheet's Extensions -> Apps Script, set SECRET (and PROFILE = 'finance' for the
 * finance feed's sheet, whose secrets are SHEET_*_FINANCE), run `buildDashboard` once
 * (it also runs `setup`), then Deploy -> New deployment -> Web app (Execute as: Me, Who has access:
 * Anyone). Put the web app URL and SECRET in the repo's SHEET_WEBHOOK_URL / SHEET_SECRET secrets.
 * After editing this script later, use Deploy -> Manage deployments -> edit -> New version, which
 * keeps the same URL.
 *
 * The daily run POSTs every open match. New jobs are appended with Status "new". For jobs already in
 * the sheet, Last seen/score/pay are refreshed and your Status and Notes are never touched. Jobs that
 * stop appearing get a Closed date, which clears if they come back. The reply lists the keys you
 * marked so the Telegram digest skips them. Changing a Status stamps Status date (onEdit).
 * Untouched ("new") jobs closed for ARCHIVE_AFTER_DAYS move to the Archive tab (same columns).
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
// Matches that closed this many days ago and were never touched (Status still "new") move to the Archive tab,
// which keeps the Matches tab and the dashboard queue small. Anything you set a Status on stays put.
const ARCHIVE_TAB = 'Archive';
const ARCHIVE_AFTER_DAYS = 14;
// Dates are written in the sheet's own time zone, pinned here; a mismatch with the script's zone
// shifted script-written dates back a day (2026-11-28) and broke the per-day counts.
const TIME_ZONE = 'Asia/Kolkata';
// Which feed this sheet belongs to: picks the skills panel below. 'tech' (default) or 'finance'.
const PROFILE = 'tech';
// Skills-in-demand panel: label and RE2 regex over the Skills column (the matcher's skill words).
const TECH_SKILLS = [
  ['Python', '\\bpython\\b'], ['Java', '\\bjava\\b'], ['Spring / Spring Boot', '\\bspring\\b'],
  ['Hibernate / JPA', '\\b(hibernate|jpa)\\b'], ['SQL', '\\bsql\\b'], ['Postgres', '\\bpostgres'],
  ['DuckDB', 'duckdb'], ['Airflow', 'airflow'], ['dbt', '\\bdbt\\b'], ['Spark', '\\bspark\\b'],
  ['Kafka', 'kafka'], ['Scraping / Playwright / Selenium', 'scraping|playwright|selenium'],
  ['FastAPI', 'fastapi'], ['Django', 'django'], ['Pandas', 'pandas'], ['ETL', '\\betl\\b'],
  ['APIs', '\\bapi\\b'], ['AWS', '\\baws\\b'], ['GCP', '\\bgcp\\b'], ['Docker', 'docker'],
  ['GitHub Actions', 'github actions'], ['LLM', '\\bllm\\b'], ['RAG', '\\brag\\b'], ['LangChain', 'langchain'],
];
// Matches the skills in profiles/finance.example.yaml.
const FINANCE_SKILLS = [
  ['SAP / S/4HANA / FICO', '\\bsap\\b|s/4hana|\\bfico\\b'], ['Oracle', 'oracle'], ['Trintech / Cadency', 'trintech|cadency'],
  ['BlackLine', 'blackline'], ['Reconciliation', 'reconciliation'], ['Month-end close', 'month[- ]end'],
  ['General ledger', 'general ledger'], ['IFRS / GAAP / Ind AS', '\\bifrs\\b|gaap|ind as'], ['CECL', '\\bcecl\\b'],
  ['Audit', '\\baudit\\b'], ['Internal controls / SOX', 'internal controls|\\bsox\\b'], ['Excel', '\\bexcel\\b'],
  ['Power BI', 'power bi'], ['Tableau', 'tableau'], ['Python', '\\bpython\\b'], ['KNIME', 'knime'],
  ['Multi-currency', 'multi-currency'], ['Intercompany', 'intercompany'], ['Ageing', 'ageing|aging'],
];
const SKILLS = PROFILE === 'finance' ? FINANCE_SKILLS : TECH_SKILLS;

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
  let archived = 0;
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
    const gone = data.filter(r => stale_(r, day));
    const keep = gone.length ? data.filter(r => !stale_(r, day)) : data;
    if (gone.length) {
      archive_(gone.map(r => r.slice(0, width)), runDate);
      sh.getRange(keep.length + 2, 1, gone.length, width).clearContent();
      archived = gone.length;
    }
    if (keep.length) sh.getRange(2, 1, keep.length, width).setValues(keep.map(r => r.slice(0, width)));
    data.length = 0;
    keep.forEach(r => data.push(r));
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
  return {ok: true, added: added.length, updated: updated, closed: closed, archived: archived, suppress: suppress};
}

// True for a row nobody acted on whose job has been gone for ARCHIVE_AFTER_DAYS.
function stale_(r, day) {
  const closed = r[COL['Closed']];
  if (!r[COL['Key']] || !(closed instanceof Date) || !(day instanceof Date)) return false;
  const status = String(r[COL['Status']] || 'new').toLowerCase();
  return status === 'new' && day.getTime() - closed.getTime() >= ARCHIVE_AFTER_DAYS * 86400000;
}

function archive_(rows, runDate) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let a = ss.getSheetByName(ARCHIVE_TAB);
  if (!a) {
    a = ss.insertSheet(ARCHIVE_TAB);
    a.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold').setBackground('#e8eaed');
    a.setFrozenRows(1);
    HIDDEN.forEach(h => a.hideColumns(COL[h] + 1));
  }
  const start = Math.max(a.getLastRow(), 1) + 1;
  const need = start + rows.length - 1 - a.getMaxRows();
  if (need > 0) a.insertRowsAfter(a.getMaxRows(), need);
  a.getRange(start, 1, rows.length, HEADERS.length).setValues(rows);
  DATE_COLS.forEach(h => a.getRange(start, COL[h] + 1, rows.length, 1).setNumberFormat('yyyy-mm-dd'));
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
// Layout v2 (2026-11-28, after a PDF check of v1): headline numbers on top; left = action queue and
// follow-ups (links shown as "open"); right = funnel table and skills chart; bottom = daily chart.
// Helper tables live in hidden columns S:AB so nothing spills over the visible panels.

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
  const grey = '#5f6368';
  const section = (a1, text) => d.getRange(a1).setValue(text).setFontWeight('bold').setFontSize(12);
  const head = (a1, values) => d.getRange(a1).setValues([values]).setFontWeight('bold').setBackground('#e8eaed');
  const st = c('Status');
  const followUp = `((${st}="applied")+(${st}="interviewing"))*` +
    `((((${c('Status date')}<TODAY()-${FOLLOW_UP_DAYS})*(${c('Status date')}<>""))+(${c('Closed')}<>""))>0)`;

  // Column grid: A-F left panels, G gap, H-J right panels, S:AB hidden helpers.
  [[1, 55], [2, 330], [3, 170], [4, 105], [5, 100], [6, 60], [7, 24], [8, 150], [9, 80], [10, 110]]
    .forEach(([col, w]) => d.setColumnWidth(col, w));
  d.getRange('A:J').setVerticalAlignment('middle');
  d.getRange('B:C').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);

  d.getRange('A1').setValue('Hiring Radar').setFontWeight('bold').setFontSize(18);
  d.getRange('D1').setFormula(`="Open matches: "&COUNTIFS(${c('Closed')},"",${c('Key')},"<>")&` +
    `"  ·  last run "&TEXT(MAX(${c('Last seen')}),"d mmm")`).setFontColor(grey);

  // Headline numbers.
  const kpis = [
    ['To review', `=COUNTIFS(${st},"new",${c('Closed')},"")`],
    ['Applied', `=SUM(COUNTIF(${st},{"applied","interviewing","offer","rejected"}))`],
    ['Interviews', `=SUM(COUNTIF(${st},{"interviewing","offer"}))`],
    ['Offers', `=COUNTIF(${st},"offer")`],
    ['Follow-ups due', `=SUMPRODUCT(${followUp})`],
    ['New, latest run', `=COUNTIFS(${c('First seen')},MAX(${c('First seen')}),${c('Closed')},"")`],
  ];
  const kpiCols = [2, 3, 4, 5, 8, 9];  // B C D E H I
  kpis.forEach(([label, f], i) => {
    d.getRange(3, kpiCols[i]).setValue(label).setFontColor(grey).setFontSize(9);
    d.getRange(4, kpiCols[i]).setFormula(f).setFontSize(20).setFontWeight('bold').setHorizontalAlignment('left');
  });
  d.getRange('A3:J4').setBackground('#f1f3f4');
  d.setRowHeight(4, 40);

  // Left 1: action queue.
  section('A6', '1. Action queue: best unreviewed open jobs');
  head('A7:F7', ['Score', 'Title', 'Company', 'Segment', 'Pay', 'Link']);
  const open = `where ${L('Status')} = 'new' and ${L('Closed')} is null order by ${L('Score')} desc limit 15`;
  d.getRange('A8').setFormula(`=IFERROR(QUERY(${data}, "select ${L('Score')}, ${L('Title')}, ${L('Company')}, ` +
    `${L('Segment')}, ${L('Pay')} ${open}", 0), "Nothing new to review")`);
  d.getRange('F8').setFormula(
    `=IFERROR(ARRAYFORMULA(HYPERLINK(QUERY(${data}, "select ${L('URL')} ${open}", 0), "open ↗")), "")`);

  // Left 2: follow-ups.
  section('A25', `2. Follow-ups: applied/interviewing, unchanged ${FOLLOW_UP_DAYS}+ days, or job closed`);
  head('A26:F26', ['Status', 'Title', 'Company', 'Since', 'Closed', 'Link']);
  const due = `where (${L('Status')} = 'applied' or ${L('Status')} = 'interviewing') and ` +
    `(${L('Status date')} < date '"&TEXT(TODAY()-${FOLLOW_UP_DAYS},"yyyy-mm-dd")&"' or ${L('Closed')} is not null) ` +
    `order by ${L('Status date')} asc limit 15`;
  d.getRange('A27').setFormula(`=IFERROR(QUERY(${data}, "select ${L('Status')}, ${L('Title')}, ${L('Company')}, ` +
    `${L('Status date')}, ${L('Closed')} ${due}", 0), "No follow-ups due")`);
  d.getRange('F27').setFormula(
    `=IFERROR(ARRAYFORMULA(HYPERLINK(QUERY(${data}, "select ${L('URL')} ${due}", 0), "open ↗")), "")`);
  d.getRange('D27:E42').setNumberFormat('d mmm');

  // Right 1: funnel table. A chart of mostly zeros said nothing; the conversions are the point.
  section('H6', '3. Funnel');
  head('H7:J7', ['Stage', 'Jobs', 'Conversion']);
  d.getRange('H8:I12').setValues([
    ['Reviewed', `=COUNTIFS(${st},"<>new",${st},"<>")`],
    ['Applied', '=C4'],
    ['Interviews', '=D4'],
    ['Offers', '=E4'],
    ['Not interested', `=COUNTIF(${st},"not interested")`],
  ]);
  d.getRange('J9:J11').setFormulas([['=IF(I8=0,"–",I9/I8)'], ['=IF(I9=0,"–",I10/I9)'], ['=IF(I10=0,"–",I11/I10)']])
    .setNumberFormat('0%').setHorizontalAlignment('right');
  d.getRange('H13').setValue('applied ÷ reviewed · interviews ÷ applied · offers ÷ interviews')
    .setFontColor(grey).setFontSize(8);

  // Right 2: skills. Charts read only VISIBLE cells: in v2 both charts read hidden helper columns and
  // the skills chart rendered blank even with ChartHiddenDimensionStrategy.SHOW_BOTH. So the sorted
  // table is shown (H17:I40) and charted; only the raw per-skill counts stay hidden in S:U.
  // Also no 'chartArea' option: with it, Sheets drew an empty frame (v3, 2026-11-28).
  section('H15', '4. Your skills in open matches');
  head('H16:I16', ['Skill', 'Open matches']);
  d.getRange('S1:U1').setValues([['skill', 'open matches', 'regex']]);
  d.getRange(2, 19, SKILLS.length, 3).setValues(SKILLS.map(([label, re], i) => [label,
    `=SUMPRODUCT(REGEXMATCH(${c('Skills')}&"", U${2 + i})*(${c('Closed')}="")*(${c('Key')}<>""))`, re]));
  d.getRange('H17').setFormula(`=SORT(S2:T${1 + SKILLS.length}, 2, FALSE)`);
  d.getRange(`H17:I${16 + SKILLS.length}`).setFontSize(9);
  d.insertChart(d.newChart().setChartType(Charts.ChartType.BAR)
    .addRange(d.getRange(`H17:I${16 + SKILLS.length}`)).setPosition(16, 11, 0, 0)
    .setOption('legend', {position: 'none'}).setOption('colors', ['#4285f4'])
    .setOption('width', 380).setOption('height', 520).build());

  // Bottom: new matches per day. Its table sits visibly under the chart (same reason as above). The
  // first sync day loaded the whole backlog, so it is left out: it would flatten every other day.
  section('A45', '5. New matches per day, last 30 days (first backlog day excluded)');
  const segs = ['india', 'remote-global', 'gig'];
  const t0 = 62;  // table A62:D92, under the chart (rows 46-60)
  d.getRange(`A${t0 - 1}`).setValue('Data for chart 5').setFontColor(grey).setFontSize(8);
  head(`A${t0}:D${t0}`, ['Day'].concat(segs));
  d.getRange(`A${t0 + 1}`).setFormula('=SEQUENCE(30, 1, TODAY()-29)');
  d.getRange(`A${t0 + 1}:A${t0 + 30}`).setNumberFormat('d mmm');
  const rows = [];
  for (let i = 1; i <= 30; i++) {
    const r = t0 + i;
    rows.push(['B', 'C', 'D'].map(col =>
      `=IF($A${r}=MIN(${c('First seen')}),0,COUNTIFS(${c('First seen')},$A${r},${c('Segment')},${col}$${t0}))`));
  }
  d.getRange(`B${t0 + 1}:D${t0 + 30}`).setFormulas(rows);
  d.getRange(`A${t0}:D${t0 + 30}`).setFontSize(8).setFontColor(grey);
  d.insertChart(d.newChart().setChartType(Charts.ChartType.COLUMN).addRange(d.getRange(`A${t0}:D${t0 + 30}`))
    .setNumHeaders(1).setPosition(46, 1, 0, 0).setOption('isStacked', true)
    .setOption('colors', ['#34a853', '#4285f4', '#fbbc04']).setOption('legend', {position: 'top'})
    .setOption('width', 820).setOption('height', 280).build());

  d.hideColumns(19, 3);  // S:U raw skill counts (not charted directly)
  d.setFrozenRows(4);
  d.setHiddenGridlines(true);
  ss.setActiveSheet(d);
}
