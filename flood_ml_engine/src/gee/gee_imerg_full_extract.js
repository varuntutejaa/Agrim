/**
 * gee_imerg_full_extract.js: IMERG V07 half-hourly rainfall, Jun-Sep 2023-2026 + 7-day May lookback
 * Built from the validated gee_imerg_event_extract.js v2 (7 Dec 2026).
 *
 * Kept from v2 (validated on 16 event windows, 11,520/11,520 non-null):
 *   - band 'precipitation' (mm/hr rate for each 30-min interval)
 *   - reducer outputs named explicitly with ee.Reducer.first().forEach(OUT) -> property names == CSV columns
 *   - sampling at REAL hotspot lon/lat, one per IMERG cell, in the native IMERG projection
 *   - precip_mm_30min = rate x 0.5; per-row image_status ('permanent' / 'provisional'); no unmask()
 * Changed:
 *   - the 5 IMERG cells and their sampling hotspots are FIXED (copied from the validated export), so the
 *     cell IDs and mapping are identical to imerg_hotspot_cell_mapping.csv; no per-run cell discovery
 *   - windows in UTC to align with the ERA5-Land features: 25 May 00:00 -> 1 Oct 00:00 UTC each year
 *   - one export task per month window (5 per year, 20 total); no size()/aggregate checks across windows
 *
 * EXPECTED ROWS (5 cells, no gaps):
 *   YYYY_00_lookback (25-31 May)  7 d x 48 =   336 half-hours x 5 =  1,680 rows
 *   YYYY_06 / YYYY_09            30 d x 48 = 1,440 x 5            =  7,200 rows each
 *   YYYY_07 / YYYY_08            31 d x 48 = 1,488 x 5            =  7,440 rows each
 *   per year 30,960 rows; 4 years 123,840 rows
 *
 * HOW TO RUN: Run -> check the 3 Console lines -> Tasks tab -> RUN all 20 'imerg_halfhourly_*' tasks.
 *   Download into one folder (e.g. Desktop/imerg_raw). Then:
 *   python3 imerg_preprocess.py --imerg-dir imerg_raw ...   (see imerg_preprocess.py header)
 */

var YEARS = [2023, 2024, 2025, 2026];
var FOLDER = 'imerg_gurugram_full';
var BAND = 'precipitation';
var OUT = ['precip_rate_mm_h', 'precip_mm_30min'];
var COLS = ['imerg_cell_id', 'sample_hotspot_id', 'sample_lat', 'sample_lon', 'cell_lat', 'cell_lon',
            'start_utc', 'end_utc', 'time_ms', 'precip_rate_mm_h', 'precip_mm_30min', 'image_status'];

// fixed sampling points: for each of the 5 validated IMERG cells, the hotspot nearest the cell centre
// (any point inside a cell returns that cell's value; central points avoid edge ambiguity)
var cells = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([77.04226, 28.510931]), {imerg_cell_id: 'I_614.50_2570.50', sample_hotspot_id: 17, sample_lat: 28.510931, sample_lon: 77.04226, cell_lat: 28.55, cell_lon: 77.05}),
  ee.Feature(ee.Geometry.Point([76.955926, 28.471652]), {imerg_cell_id: 'I_615.50_2569.50', sample_hotspot_id: 19, sample_lat: 28.471652, sample_lon: 76.955926, cell_lat: 28.45, cell_lon: 76.95}),
  ee.Feature(ee.Geometry.Point([77.04544938112207, 28.453822325874043]), {imerg_cell_id: 'I_615.50_2570.50', sample_hotspot_id: 44, sample_lat: 28.453822325874043, sample_lon: 77.04544938112207, cell_lat: 28.45, cell_lon: 77.05}),
  ee.Feature(ee.Geometry.Point([77.14457666, 28.429778333]), {imerg_cell_id: 'I_615.50_2571.50', sample_hotspot_id: 78, sample_lat: 28.429778333, sample_lon: 77.14457666, cell_lat: 28.45, cell_lon: 77.15}),
  ee.Feature(ee.Geometry.Point([77.062405, 28.354326]), {imerg_cell_id: 'I_616.50_2570.50', sample_hotspot_id: 74, sample_lat: 28.354326, sample_lon: 77.062405, cell_lat: 28.35, cell_lon: 77.05})
]);

var IMERG = ee.ImageCollection('NASA/GPM_L3/IMERG_V07');
var probe = ee.Image(IMERG.filterDate('2025-07-31T09:30:00Z', '2025-07-31T10:00:00Z').first());
var proj = probe.select(BAND).projection();

function sampleImage(img) {
  var t0 = img.date();
  var vals = img.select(BAND).rename(OUT[0]).addBands(img.select(BAND).multiply(0.5).rename(OUT[1]));
  var status = ee.Algorithms.If(img.propertyNames().contains('status'), img.get('status'), 'property_missing');
  return vals.reduceRegions({collection: cells, reducer: ee.Reducer.first().forEach(OUT), crs: proj})
    .map(function (f) {
      return f.set({
        start_utc: t0.format("YYYY-MM-dd'T'HH:mm:ss'Z'", 'UTC'),
        end_utc: ee.Date(img.get('system:time_end')).format("YYYY-MM-dd'T'HH:mm:ss'Z'", 'UTC'),
        time_ms: t0.millis(), image_status: status
      }).setGeometry(null);
    });
}

// --- 4 cheap checks on ONE known half-hour (no collection-wide aggregation)
print('0. Cell-ID check (gy_gx from the native grid must equal imerg_cell_id):',
      ee.Image.pixelCoordinates(proj).rename(['gx', 'gy'])
        .reduceRegions({collection: cells, reducer: ee.Reducer.first().forEach(['gx', 'gy']), crs: proj})
        .select(['imerg_cell_id', 'gx', 'gy']));
print('1. Band present:', probe.bandNames().contains(BAND), ' status:', probe.get('status'));
var chk = sampleImage(probe);
print('2. Five cells, 31 Jul 2025 15:00-15:30 IST (values must be numbers, same as the validated test):',
      chk.select(['imerg_cell_id', 'sample_hotspot_id', 'precip_rate_mm_h', 'precip_mm_30min', 'image_status']));
print('3. Column names on a sampled row:', ee.Feature(chk.first()).propertyNames());

function pad(n) { return (n < 10 ? '0' : '') + n; }
function exportWindow(start, end, label) {
  var rows = IMERG.filterDate(start, end).map(sampleImage).flatten();
  Export.table.toDrive({collection: rows, description: 'imerg_halfhourly_' + label, folder: FOLDER,
    fileNamePrefix: 'imerg_halfhourly_' + label, fileFormat: 'CSV', selectors: COLS});
}
YEARS.forEach(function (y) {
  exportWindow(ee.Date.fromYMD(y, 5, 25), ee.Date.fromYMD(y, 6, 1), y + '_00_lookback');   // UTC
  for (var m = 6; m <= 9; m++) {
    exportWindow(ee.Date.fromYMD(y, m, 1), ee.Date.fromYMD(y, m + 1, 1), y + '_' + pad(m));
  }
});
