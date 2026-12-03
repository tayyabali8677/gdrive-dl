/**
 * URL → Google Drive  (Google Apps Script Web App)
 * =================================================
 * Deploy this as a Web App:
 *   Extensions → Apps Script → Deploy → New deployment
 *   Type: Web App  |  Execute as: Me  |  Who has access: Anyone
 *
 * After deploy you get a URL like:
 *   https://script.google.com/macros/s/AKfyc.../exec
 * Pass that as GDRIVE_SCRIPT_URL in your environment.
 *
 * API (POST application/json):
 *   { "url": "https://...", "folder": "FOLDER_ID_OR_NAME", "filename": "optional" }
 *
 * API (GET — quick test):
 *   ?url=https://...&folder=FOLDER_ID&filename=optional
 *
 * Returns JSON:
 *   { "ok": true, "id": "DRIVE_FILE_ID", "name": "filename", "size": 12345 }
 *   { "ok": false, "error": "..." }
 */

// ─── helpers ────────────────────────────────────────────────────────────────

function _ok(payload) {
  return ContentService
    .createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
}

function _err(msg) {
  return ContentService
    .createTextOutput(JSON.stringify({ ok: false, error: msg }))
    .setMimeType(ContentService.MimeType.JSON);
}

function _resolveFolder(folderRef) {
  if (!folderRef) return DriveApp.getRootFolder();

  // Try it as a folder ID first
  try {
    return DriveApp.getFolderById(folderRef);
  } catch (e) {}

  // Fall back: search by name under root
  var it = DriveApp.getFoldersByName(folderRef);
  if (it.hasNext()) return it.next();

  // Create it if it doesn't exist
  return DriveApp.createFolder(folderRef);
}

function _filenameFromUrl(url) {
  try {
    var parts = url.split('?')[0].split('/');
    var last = decodeURIComponent(parts[parts.length - 1]);
    if (last && last.indexOf('.') !== -1) return last;
  } catch (e) {}
  return 'download_' + new Date().getTime();
}

// ─── core ────────────────────────────────────────────────────────────────────

function _handle(params) {
  var url      = (params.url      || '').trim();
  var folder   = (params.folder   || '').trim();
  var filename = (params.filename || '').trim();

  if (!url) return _err('url is required');

  // Fetch the URL (Google's servers do the actual network request)
  var response;
  try {
    response = UrlFetchApp.fetch(url, {
      muteHttpExceptions: true,
      followRedirects: true,
      validateHttpsCertificates: false
    });
  } catch (e) {
    return _err('fetch failed: ' + e.message);
  }

  var code = response.getResponseCode();
  if (code < 200 || code >= 300) {
    return _err('remote server returned HTTP ' + code);
  }

  var blob     = response.getBlob();
  var name     = filename || _filenameFromUrl(url);

  // Try to give the blob a proper content type from the response headers
  var ct = response.getHeaders()['Content-Type'] || '';
  if (ct) blob.setContentType(ct.split(';')[0].trim());
  blob.setName(name);

  var targetFolder = _resolveFolder(folder);
  var file = targetFolder.createFile(blob);

  return _ok({
    ok:     true,
    id:     file.getId(),
    name:   file.getName(),
    size:   file.getSize(),
    url:    file.getUrl(),
    folder: targetFolder.getName()
  });
}

// ─── entry points ────────────────────────────────────────────────────────────

function doPost(e) {
  try {
    var params = JSON.parse(e.postData.contents);
    return _handle(params);
  } catch (ex) {
    return _err('bad request: ' + ex.message);
  }
}

function doGet(e) {
  return _handle(e.parameter || {});
}
