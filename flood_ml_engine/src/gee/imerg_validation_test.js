/**
 * imerg_validation_test.js: lightweight standalone check (runs in seconds; exports nothing)
 * Proves the sampler returns real numbers at real hotspot coordinates before any export.
 * PASS criteria (all must hold):
 *   A. 'precipitation' is in the band list
 *   B. the 5 points print the hotspot lon/lat you expect (77.0-77.1 E, 28.4-28.5 N)
 *   C. method 1 (reduceRegions + forEach outputs) and method 2 (reduceRegion per point) give identical values
 *   D. at least one value is non-null; values are >= 0; mm_30min == rate x 0.5
 *   E. 'status' (or its absence) is shown, so provisional vs permanent can be recorded
 */
var IMERG = ee.ImageCollection('NASA/GPM_L3/IMERG_V07');
var img = ee.Image(IMERG.filterDate('2025-07-31T09:30:00Z', '2025-07-31T10:00:00Z').first());  // 15:00-15:30 IST
var proj = img.select('precipitation').projection();

var pts = ee.FeatureCollection([          // one real hotspot in each of the 5 expected IMERG cells
  ee.Feature(ee.Geometry.Point([77.006215, 28.48708]),  {hotspot_id: 125}),  // Surat Nagar, old city
  ee.Feature(ee.Geometry.Point([77.102205, 28.488572]), {hotspot_id: 1}),    // Budwala booster, NE
  ee.Feature(ee.Geometry.Point([77.067002, 28.501758]), {hotspot_id: 10}),   // Sector 21, north
  ee.Feature(ee.Geometry.Point([77.07395, 28.376033]),  {hotspot_id: 58}),   // Dhumaspur, south
  ee.Feature(ee.Geometry.Point([76.955926, 28.471652]), {hotspot_id: 19})    // Dhankot, west
]);

print('A. bands:', img.bandNames(), 'has precipitation:', img.bandNames().contains('precipitation'));
print('E. status:', ee.Algorithms.If(img.propertyNames().contains('status'), img.get('status'), 'property_missing'),
      'time_start:', img.date().format("YYYY-MM-dd'T'HH:mm'Z'", 'UTC'));

var vals = img.select('precipitation').rename('rate').addBands(img.select('precipitation').multiply(0.5).rename('mm30'));
var m1 = vals.reduceRegions({collection: pts, reducer: ee.Reducer.first().forEach(['rate', 'mm30']), crs: proj})
  .map(function (f) { var c = f.geometry().coordinates(); return f.set({lon: c.get(0), lat: c.get(1)}); });
print('B/C/D. method 1 (reduceRegions):', m1.select(['hotspot_id', 'lon', 'lat', 'rate', 'mm30']));

var m2 = pts.map(function (f) {
  var r = vals.reduceRegion({reducer: ee.Reducer.first(), geometry: f.geometry(), crs: proj});
  return f.set({rate_m2: r.get('rate'), mm30_m2: r.get('mm30')});
});
print('C. method 2 (reduceRegion per point):', m2.select(['hotspot_id', 'rate_m2', 'mm30_m2']));
print('D. non-null count (must be > 0):', m1.filter(ee.Filter.notNull(['rate'])).size());
print('   Reminder: single-band reduceRegions with first() would name the column "first":',
      img.select('precipitation').reduceRegions({collection: pts.limit(1), reducer: ee.Reducer.first(), crs: proj})
        .first().propertyNames());
