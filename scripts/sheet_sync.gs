/** @OnlyCurrentDoc  Limits access to this one spreadsheet (scope spreadsheets.currentonly). */
/**
 * Hiring Radar -> Google Sheet sync (design §17). Paste into the sheet's Extensions -> Apps Script,
 * set SECRET, run `setup` once, then Deploy -> New deployment -> Web app
 * (Execute as: Me, Who has access: Anyone). Put the web app URL and SECRET in the repo's
 * SHEET_WEBHOOK_URL / SHEET_SECRET Actions secrets.
 *
 * The daily run POSTs every open match. New jobs are appended with Status "new". For jobs already in
 * the sheet, Last seen/score/pay are refreshed and your Status and Notes are never touched. Jobs that
 * stop appearing get a Closed date, which clears if they come back. The reply lists the keys you
 * marked so the Telegram digest skips them.
 */
const SECRET = 'CHANGE_ME';
const SHEET_NAME = ''; // '' = first tab
const HEADERS = ['Status', 'First seen', 'Segment', 'Score', 'Title', 'Company', 'Location', 'Pay', 'Why',
                 'Link', 'Notes', 'Last seen', 'Closed', 'Key'];
const STATUSES = ['new', 'interested', 'applied', 'interviewing', 'offer', 'rejected', 'not interested'];
// Statuses that mean "don't put this in the Telegram digest again".
const SUPPRESS = ['interested', 'applied', 'interviewing', 'offer', 'rejected', 'not interested'];
const COL = Object.fromEntries(HEADERS.map((h, i) => [h, i]));

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  return SHEET_NAME ? ss.getSheetByName(SHEET_NAME) : ss.getSheets()[0];
}

// Job titles come from the open web: never let one start a formula.
function safe_(v) {
  const s = v == null ? '' : String(v);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function link_(url) {
  return url ? '=HYPERLINK("' + String(url).replace(/"/g, '%22') + '","open")' : '';
}

function setup() {
  const sh = sheet_();
  sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold').setBackground('#e8eaed');
  sh.setFrozenRows(1);
  sh.setFrozenColumns(1);
  const rule = SpreadsheetApp.newDataValidation().requireValueInList(STATUSES, true).setAllowInvalid(false).build();
  sh.getRange(2, COL['Status'] + 1, sh.getMaxRows() - 1, 1).setDataValidation(rule);
  const widths = {Status: 110, 'First seen': 90, Segment: 100, Score: 55, Title: 320, Company: 150, Location: 200,
                  Pay: 100, Why: 280, Link: 55, Notes: 220, 'Last seen': 90, Closed: 90, Key: 120};
  Object.entries(widths).forEach(([h, w]) => sh.setColumnWidth(COL[h] + 1, w));
  sh.hideColumns(COL['Key'] + 1);
  const closed = sh.getRange(2, 1, sh.getMaxRows() - 1, HEADERS.length);
  const letter = String.fromCharCode(65 + COL['Closed']);
  sh.setConditionalFormatRules([
    SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=$' + letter + '2<>""')
      .setFontColor('#9aa0a6').setRanges([closed]).build(),
  ]);
  if (!sh.getFilter()) sh.getRange(1, 1, Math.max(sh.getLastRow(), 2), HEADERS.length).createFilter();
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
  const last = sh.getLastRow();
  const width = HEADERS.length;
  const data = last > 1 ? sh.getRange(2, 1, last - 1, width).getValues() : [];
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
      r[COL['First seen']] = runDate;
      fill_(r, m, runDate);
      added.push(r);
    } else {
      fill_(data[i], m, runDate);
      data[i][COL['Closed']] = '';
      updated++;
    }
  });
  let closed = 0;
  data.forEach(r => {
    if (r[COL['Key']] && !seen[r[COL['Key']]] && !r[COL['Closed']]) { r[COL['Closed']] = runDate; closed++; }
  });
  if (data.length) {
    // Links are formulas: write them back as formulas, everything else as values.
    data.forEach(r => { r[COL['Link']] = r._url !== undefined ? link_(r._url) : r[COL['Link']]; });
    const linkCol = COL['Link'];
    const formulas = sh.getRange(2, linkCol + 1, data.length, 1).getFormulas();
    data.forEach((r, i) => { if (r._url === undefined) r[linkCol] = formulas[i][0] || r[linkCol]; });
    sh.getRange(2, 1, data.length, width).setValues(data.map(r => r.slice(0, width)));
  }
  if (added.length) {
    added.forEach(r => { r[COL['Link']] = link_(r._url); });
    const start = sh.getLastRow() + 1;
    const need = start + added.length - 1 - sh.getMaxRows();
    if (need > 0) sh.insertRowsAfter(sh.getMaxRows(), need);
    sh.getRange(start, 1, added.length, width).setValues(added.map(r => r.slice(0, width)));
    const rule = SpreadsheetApp.newDataValidation().requireValueInList(STATUSES, true).setAllowInvalid(false).build();
    sh.getRange(start, COL['Status'] + 1, added.length, 1).setDataValidation(rule);
  }
  const all = data.concat(added);
  const suppress = all.filter(r => SUPPRESS.indexOf(String(r[COL['Status']])) >= 0).map(r => r[COL['Key']]);
  return {ok: true, added: added.length, updated: updated, closed: closed, suppress: suppress};
}

function fill_(r, m, runDate) {
  r[COL['Segment']] = safe_(m.segment);
  r[COL['Score']] = m.score;
  r[COL['Title']] = safe_(m.title);
  r[COL['Company']] = safe_(m.company);
  r[COL['Location']] = safe_(m.location);
  r[COL['Pay']] = safe_(m.pay);
  r[COL['Why']] = safe_(m.why);
  r[COL['Last seen']] = runDate;
  r[COL['Key']] = m.key;
  r._url = m.url;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
