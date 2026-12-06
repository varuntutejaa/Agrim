/**
 * gee_imerg_event_extract.js  (v2, 7 Dec 2026): IMERG V07 half-hourly rainfall for the documented flood dates
 *
 * v1 BUG (root cause of "non-null samples: 0"):
 *   reduceRegions(..., ee.Reducer.first()) on a SINGLE-BAND image names the output property 'first',
 *   not the band name. v1 exported a column 'precip_rate_mm_h' that never existed, so every row was empty.
 *   (The ERA5 script sampled 2 bands, where Earth Engine keeps band names, so it was not affected.)
 * v2 FIXES:
 *   - reducer outputs named explicitly: ee.Reducer.first().forEach([...OUT]), so property names == export columns
 *   - band name checked against the image before use ('precipitation' in V07; V06 used 'precipitationCal')
 *   - sampling geometry = the hotspot's own lon/lat (never grid indices); grid indices only build the cell ID
 *   - native IMERG projection for sampling; cell centres derived from the asset's own transform
 *   - mm per 30-min interval = rate (mm/h) x 0.5, exported next to the rate
 *   - image 'status' retained per row (provisional vs permanent); 'property_missing' if the asset lacks it
 *   - no unmask(): a missing/masked value stays empty, never 0
 *   - light checks only: one test window first (MODE = 'test'), no per-event size() prints, no global sorts
 *
 * HOW TO RUN
 *   1. MODE = 'test' -> Run. Check the Console: band list, status, 5 sample points with lon/lat and values,
 *      non-null count for the test storm (must be > 0). Optionally run the 'imerg_test_window' export task.
 *   2. If the checks pass, set MODE = 'all' -> Run -> start the 'imerg_event_halfhourly' + mapping tasks.
 */

var MODE = 'test';                         // 'test' (one storm) or 'all' (16 events)
var TEST_EVENT = {id: 'R2025-07-31', date: '2025-07-31'};   // ERA5 peak ~15:30 IST; 66 mm reported
var FOLDER = 'imerg_gurugram_check';
var BAND = 'precipitation';                // IMERG V07 calibrated precipitation rate, mm/hr
var OUT = ['precip_rate_mm_h', 'precip_mm_30min'];

var EVENTS = [
  {id: 'R2023-07-04', date: '2023-07-04'},
  {id: 'R2023-07-09', date: '2023-07-09'},
  {id: 'R2024-06-28', date: '2024-06-28'},
  {id: 'R2024-08-11', date: '2024-08-11'},
  {id: 'R2024-09-04', date: '2024-09-04'},
  {id: 'R2024-09-06', date: '2024-09-06'},
  {id: 'R2025-07-09', date: '2025-07-09'},
  {id: 'R2025-07-31', date: '2025-07-31'},
  {id: 'R2025-09-01', date: '2025-09-01'},
  {id: 'R2026-07-07', date: '2026-07-07'},
  {id: 'R2026-07-28', date: '2026-07-28'},
  {id: 'R2026-08-04', date: '2026-08-04'},
  {id: 'R2026-08-07', date: '2026-08-07'},
  {id: 'R2026-08-24', date: '2026-08-24'},
  {id: 'R2026-08-25', date: '2026-08-25'},
  {id: 'R2026-09-05', date: '2026-09-05'}
];

var hotspots = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([77.102205, 28.488572]), {hotspot_id: 1}),
  ee.Feature(ee.Geometry.Point([77.099612, 28.48003]), {hotspot_id: 2}),
  ee.Feature(ee.Geometry.Point([77.094202, 28.479154]), {hotspot_id: 3}),
  ee.Feature(ee.Geometry.Point([77.058738, 28.492295]), {hotspot_id: 6}),
  ee.Feature(ee.Geometry.Point([77.064395, 28.487753]), {hotspot_id: 9}),
  ee.Feature(ee.Geometry.Point([77.067002, 28.501758]), {hotspot_id: 10}),
  ee.Feature(ee.Geometry.Point([77.067662, 28.512149]), {hotspot_id: 11}),
  ee.Feature(ee.Geometry.Point([77.061334, 28.50193]), {hotspot_id: 12}),
  ee.Feature(ee.Geometry.Point([77.066475, 28.508526]), {hotspot_id: 13}),
  ee.Feature(ee.Geometry.Point([77.03767, 28.504993]), {hotspot_id: 14}),
  ee.Feature(ee.Geometry.Point([77.019745, 28.49628333]), {hotspot_id: 15}),
  ee.Feature(ee.Geometry.Point([77.031295, 28.51115333]), {hotspot_id: 16}),
  ee.Feature(ee.Geometry.Point([77.04226, 28.510931]), {hotspot_id: 17}),
  ee.Feature(ee.Geometry.Point([76.955926, 28.471652]), {hotspot_id: 19}),
  ee.Feature(ee.Geometry.Point([76.9809216, 28.459073]), {hotspot_id: 20}),
  ee.Feature(ee.Geometry.Point([76.9857277, 28.4682883]), {hotspot_id: 21}),
  ee.Feature(ee.Geometry.Point([76.992743, 28.478685]), {hotspot_id: 22}),
  ee.Feature(ee.Geometry.Point([76.9955748, 28.4706201]), {hotspot_id: 23}),
  ee.Feature(ee.Geometry.Point([76.995089, 28.4694946]), {hotspot_id: 24}),
  ee.Feature(ee.Geometry.Point([76.9951976, 28.4690379]), {hotspot_id: 25}),
  ee.Feature(ee.Geometry.Point([76.9957591, 28.4686879]), {hotspot_id: 26}),
  ee.Feature(ee.Geometry.Point([76.991622, 28.446052]), {hotspot_id: 27}),
  ee.Feature(ee.Geometry.Point([76.995829, 28.451613]), {hotspot_id: 28}),
  ee.Feature(ee.Geometry.Point([77.004263, 28.452512]), {hotspot_id: 29}),
  ee.Feature(ee.Geometry.Point([77.005661, 28.43887]), {hotspot_id: 30}),
  ee.Feature(ee.Geometry.Point([76.99975, 28.444206]), {hotspot_id: 31}),
  ee.Feature(ee.Geometry.Point([77.006008, 28.449098]), {hotspot_id: 32}),
  ee.Feature(ee.Geometry.Point([77.025965, 28.447337]), {hotspot_id: 33}),
  ee.Feature(ee.Geometry.Point([77.018624, 28.439266]), {hotspot_id: 34}),
  ee.Feature(ee.Geometry.Point([77.018813, 28.44302]), {hotspot_id: 35}),
  ee.Feature(ee.Geometry.Point([77.0528011, 28.430144]), {hotspot_id: 36}),
  ee.Feature(ee.Geometry.Point([77.035729, 28.43708]), {hotspot_id: 37}),
  ee.Feature(ee.Geometry.Point([77.052353, 28.43807]), {hotspot_id: 38}),
  ee.Feature(ee.Geometry.Point([77.054377, 28.440466]), {hotspot_id: 39}),
  ee.Feature(ee.Geometry.Point([77.055261, 28.446411]), {hotspot_id: 40}),
  ee.Feature(ee.Geometry.Point([77.04267416878426, 28.45457384545627]), {hotspot_id: 42}),
  ee.Feature(ee.Geometry.Point([77.04201403689488, 28.460983716779324]), {hotspot_id: 43}),
  ee.Feature(ee.Geometry.Point([77.04544938112207, 28.453822325874043]), {hotspot_id: 44}),
  ee.Feature(ee.Geometry.Point([77.04857849109919, 28.46407179037433]), {hotspot_id: 45}),
  ee.Feature(ee.Geometry.Point([77.0552324678936, 28.446715679698045]), {hotspot_id: 46}),
  ee.Feature(ee.Geometry.Point([77.03481040360523, 28.451675567723687]), {hotspot_id: 47}),
  ee.Feature(ee.Geometry.Point([77.064065, 28.434887]), {hotspot_id: 49}),
  ee.Feature(ee.Geometry.Point([77.074298, 28.417193]), {hotspot_id: 50}),
  ee.Feature(ee.Geometry.Point([77.064471, 28.4321]), {hotspot_id: 51}),
  ee.Feature(ee.Geometry.Point([77.057529, 28.408213]), {hotspot_id: 55}),
  ee.Feature(ee.Geometry.Point([77.058406, 28.412003]), {hotspot_id: 56}),
  ee.Feature(ee.Geometry.Point([77.05495, 28.400554]), {hotspot_id: 57}),
  ee.Feature(ee.Geometry.Point([77.07395, 28.376033]), {hotspot_id: 58}),
  ee.Feature(ee.Geometry.Point([77.074752, 28.377364]), {hotspot_id: 59}),
  ee.Feature(ee.Geometry.Point([77.066523, 28.393465]), {hotspot_id: 60}),
  ee.Feature(ee.Geometry.Point([77.079962, 28.406628]), {hotspot_id: 61}),
  ee.Feature(ee.Geometry.Point([77.043733, 28.410535]), {hotspot_id: 62}),
  ee.Feature(ee.Geometry.Point([77.039786, 28.411234]), {hotspot_id: 63}),
  ee.Feature(ee.Geometry.Point([77.035591, 28.411269]), {hotspot_id: 64}),
  ee.Feature(ee.Geometry.Point([77.031686, 28.409884]), {hotspot_id: 65}),
  ee.Feature(ee.Geometry.Point([77.009124, 28.4145231]), {hotspot_id: 66}),
  ee.Feature(ee.Geometry.Point([77.005692, 28.428727]), {hotspot_id: 67}),
  ee.Feature(ee.Geometry.Point([77.01369, 28.422028]), {hotspot_id: 68}),
  ee.Feature(ee.Geometry.Point([77.0453745, 28.4005059]), {hotspot_id: 69}),
  ee.Feature(ee.Geometry.Point([77.043861, 28.390209]), {hotspot_id: 70}),
  ee.Feature(ee.Geometry.Point([77.054534, 28.398156]), {hotspot_id: 71}),
  ee.Feature(ee.Geometry.Point([77.052945, 28.388121]), {hotspot_id: 72}),
  ee.Feature(ee.Geometry.Point([77.078915, 28.361118]), {hotspot_id: 73}),
  ee.Feature(ee.Geometry.Point([77.062405, 28.354326]), {hotspot_id: 74}),
  ee.Feature(ee.Geometry.Point([77.065527, 28.348545]), {hotspot_id: 75}),
  ee.Feature(ee.Geometry.Point([77.1096, 28.42204]), {hotspot_id: 77}),
  ee.Feature(ee.Geometry.Point([77.14457666, 28.429778333]), {hotspot_id: 78}),
  ee.Feature(ee.Geometry.Point([77.094937, 28.420036]), {hotspot_id: 80}),
  ee.Feature(ee.Geometry.Point([77.096659, 28.393222]), {hotspot_id: 81}),
  ee.Feature(ee.Geometry.Point([77.097278, 28.393006]), {hotspot_id: 82}),
  ee.Feature(ee.Geometry.Point([77.096738, 28.39301]), {hotspot_id: 83}),
  ee.Feature(ee.Geometry.Point([77.095611, 28.405003]), {hotspot_id: 84}),
  ee.Feature(ee.Geometry.Point([77.0888355, 28.4394786]), {hotspot_id: 87}),
  ee.Feature(ee.Geometry.Point([77.0810635, 28.4300435]), {hotspot_id: 88}),
  ee.Feature(ee.Geometry.Point([77.10503222, 28.43490863405773]), {hotspot_id: 89}),
  ee.Feature(ee.Geometry.Point([77.0741072, 28.4206034]), {hotspot_id: 90}),
  ee.Feature(ee.Geometry.Point([77.085117, 28.4163823]), {hotspot_id: 91}),
  ee.Feature(ee.Geometry.Point([77.079777, 28.468223]), {hotspot_id: 92}),
  ee.Feature(ee.Geometry.Point([77.077308, 28.47669]), {hotspot_id: 93}),
  ee.Feature(ee.Geometry.Point([77.079653, 28.469133]), {hotspot_id: 94}),
  ee.Feature(ee.Geometry.Point([77.0904361, 28.4740801]), {hotspot_id: 97}),
  ee.Feature(ee.Geometry.Point([77.081424, 28.45418]), {hotspot_id: 98}),
  ee.Feature(ee.Geometry.Point([77.07237, 28.447259]), {hotspot_id: 99}),
  ee.Feature(ee.Geometry.Point([77.064886, 28.447367]), {hotspot_id: 100}),
  ee.Feature(ee.Geometry.Point([77.060052, 28.458293]), {hotspot_id: 101}),
  ee.Feature(ee.Geometry.Point([77.0611712, 28.4590552]), {hotspot_id: 102}),
  ee.Feature(ee.Geometry.Point([77.06314722, 28.457384198]), {hotspot_id: 103}),
  ee.Feature(ee.Geometry.Point([77.05405, 28.4762397]), {hotspot_id: 104}),
  ee.Feature(ee.Geometry.Point([77.0618971, 28.4848073]), {hotspot_id: 105}),
  ee.Feature(ee.Geometry.Point([77.0507599, 28.4715522]), {hotspot_id: 106}),
  ee.Feature(ee.Geometry.Point([77.0402416, 28.4711101]), {hotspot_id: 107}),
  ee.Feature(ee.Geometry.Point([77.035213, 28.478481]), {hotspot_id: 108}),
  ee.Feature(ee.Geometry.Point([77.034906, 28.476209]), {hotspot_id: 109}),
  ee.Feature(ee.Geometry.Point([77.0362136, 28.4574472]), {hotspot_id: 110}),
  ee.Feature(ee.Geometry.Point([77.0369076, 28.4567118]), {hotspot_id: 111}),
  ee.Feature(ee.Geometry.Point([77.0322882, 28.4623387]), {hotspot_id: 112}),
  ee.Feature(ee.Geometry.Point([77.0314581, 28.4585113]), {hotspot_id: 113}),
  ee.Feature(ee.Geometry.Point([77.0296787, 28.4480373]), {hotspot_id: 114}),
  ee.Feature(ee.Geometry.Point([77.0325189, 28.4528888]), {hotspot_id: 115}),
  ee.Feature(ee.Geometry.Point([77.016491, 28.449237]), {hotspot_id: 116}),
  ee.Feature(ee.Geometry.Point([77.010123, 28.457897]), {hotspot_id: 117}),
  ee.Feature(ee.Geometry.Point([77.01203, 28.460398]), {hotspot_id: 118}),
  ee.Feature(ee.Geometry.Point([77.018694, 28.462491]), {hotspot_id: 119}),
  ee.Feature(ee.Geometry.Point([77.0278116, 28.4682442]), {hotspot_id: 123}),
  ee.Feature(ee.Geometry.Point([77.011929, 28.465266]), {hotspot_id: 124}),
  ee.Feature(ee.Geometry.Point([77.006215, 28.48708]), {hotspot_id: 125}),
  ee.Feature(ee.Geometry.Point([77.006475, 28.481755]), {hotspot_id: 126}),
  ee.Feature(ee.Geometry.Point([77.001113, 28.485158]), {hotspot_id: 127}),
  ee.Feature(ee.Geometry.Point([77.012811, 28.484325]), {hotspot_id: 128}),
  ee.Feature(ee.Geometry.Point([77.009221, 28.47511]), {hotspot_id: 129}),
  ee.Feature(ee.Geometry.Point([77.009221, 28.47511]), {hotspot_id: 130}),
  ee.Feature(ee.Geometry.Point([77.006334, 28.495367]), {hotspot_id: 131}),
  ee.Feature(ee.Geometry.Point([77.006604, 28.493615]), {hotspot_id: 132}),
  ee.Feature(ee.Geometry.Point([77.005764, 28.492844]), {hotspot_id: 133}),
  ee.Feature(ee.Geometry.Point([77.00564, 28.49233]), {hotspot_id: 134}),
  ee.Feature(ee.Geometry.Point([77.004828, 28.490451]), {hotspot_id: 135}),
  ee.Feature(ee.Geometry.Point([77.00206, 28.490176]), {hotspot_id: 136}),
  ee.Feature(ee.Geometry.Point([77.005922, 28.483926]), {hotspot_id: 137}),
  ee.Feature(ee.Geometry.Point([77.005733, 28.483984]), {hotspot_id: 138}),
  ee.Feature(ee.Geometry.Point([77.007244, 28.486648]), {hotspot_id: 139}),
  ee.Feature(ee.Geometry.Point([77.006831, 28.48673]), {hotspot_id: 140}),
  ee.Feature(ee.Geometry.Point([77.006215, 28.48708]), {hotspot_id: 141}),
  ee.Feature(ee.Geometry.Point([77.016686, 28.477787]), {hotspot_id: 144}),
  ee.Feature(ee.Geometry.Point([77.015282, 28.490243]), {hotspot_id: 145}),
  ee.Feature(ee.Geometry.Point([77.011921, 28.486968]), {hotspot_id: 146}),
  ee.Feature(ee.Geometry.Point([77.011567, 28.48786]), {hotspot_id: 147}),
  ee.Feature(ee.Geometry.Point([77.013175, 28.490448]), {hotspot_id: 148}),
  ee.Feature(ee.Geometry.Point([77.02287, 28.490075]), {hotspot_id: 153}),
  ee.Feature(ee.Geometry.Point([77.02628, 28.452418]), {hotspot_id: 154}),
  ee.Feature(ee.Geometry.Point([77.00941, 28.468794]), {hotspot_id: 155}),
  ee.Feature(ee.Geometry.Point([77.014062, 28.468684]), {hotspot_id: 156})
]);

// ------------------------------------------------------------ dataset + band check
var IMERG = ee.ImageCollection('NASA/GPM_L3/IMERG_V07');
var probe = ee.Image(IMERG.filterDate('2025-07-31T09:00:00Z', '2025-07-31T09:30:00Z').first());
print('1. Bands in IMERG_V07:', probe.bandNames());
print('   Is "' + BAND + '" present?', probe.bandNames().contains(BAND));
print('   Image properties (status field?):', probe.propertyNames());
var proj = probe.select(BAND).projection();
print('2. Native projection:', proj, 'nominal scale (m):', proj.nominalScale());

// ------------------------------------------------------------ hotspot -> IMERG cell
var T = ee.List(ee.Dictionary(ee.Algorithms.Describe(proj)).get('transform'));  // [sx, shx, x0, shy, sy, y0]
var mapping = ee.Image.pixelCoordinates(proj).rename(['gx', 'gy'])
  .reduceRegions({collection: hotspots, reducer: ee.Reducer.first().forEach(['gx', 'gy']), crs: proj})
  .map(function (f) {
    var gx = ee.Number(f.get('gx')), gy = ee.Number(f.get('gy'));
    var c = f.geometry().coordinates();                       // the hotspot's real lon/lat
    return f.set({
      imerg_cell_id: ee.String('I_').cat(gy.format('%.2f')).cat('_').cat(gx.format('%.2f')),
      cell_lon: ee.Number(T.get(2)).add(gx.multiply(T.get(0))).add(gy.multiply(T.get(1))),
      cell_lat: ee.Number(T.get(5)).add(gy.multiply(T.get(4))).add(gx.multiply(T.get(3))),
      hotspot_lon: c.get(0), hotspot_lat: c.get(1)
    });
  });
// one sampling point per cell = a real hotspot location inside that cell
var cells = mapping.distinct('imerg_cell_id').map(function (f) {
  return ee.Feature(f.geometry(), {imerg_cell_id: f.get('imerg_cell_id'), cell_lon: f.get('cell_lon'),
                                   cell_lat: f.get('cell_lat'), sample_hotspot_id: f.get('hotspot_id'),
                                   sample_lon: f.get('hotspot_lon'), sample_lat: f.get('hotspot_lat')});
});

// ------------------------------------------------------------ per-image sampler (no unmask!)
function sampleImage(img, extra) {
  var t0 = img.date();
  var vals = img.select(BAND).rename(OUT[0])
               .addBands(img.select(BAND).multiply(0.5).rename(OUT[1]));     // mm/h x 0.5 h = mm per 30 min
  var status = ee.Algorithms.If(img.propertyNames().contains('status'), img.get('status'), 'property_missing');
  return vals.reduceRegions({collection: cells, reducer: ee.Reducer.first().forEach(OUT), crs: proj})
    .map(function (f) {
      return f.set(extra).set({
        start_utc: t0.format("YYYY-MM-dd'T'HH:mm:ss'Z'", 'UTC'),
        end_utc: ee.Date(img.get('system:time_end')).format("YYYY-MM-dd'T'HH:mm:ss'Z'", 'UTC'),
        time_ms: t0.millis(), image_status: status
      }).setGeometry(null);
    });
}
var COLS = ['rain_event_id', 'event_date_ist', 'imerg_cell_id', 'sample_hotspot_id', 'sample_lat', 'sample_lon',
            'start_utc', 'end_utc', 'time_ms', 'precip_rate_mm_h', 'precip_mm_30min', 'image_status'];

function eventCollection(e) {
  var d = ee.Date(e.date, 'Asia/Kolkata');
  return IMERG.filterDate(d.advance(-1, 'day'), d.advance(2, 'day'))
    .map(function (img) { return sampleImage(img, {rain_event_id: e.id, event_date_ist: e.date}); }).flatten();
}

// ------------------------------------------------------------ TEST: one storm, small and cheap
var testHour = IMERG.filterDate('2025-07-31T09:00:00Z', '2025-07-31T11:00:00Z');   // 4 half-hours, 14:30-16:30 IST
var testRows = testHour.map(function (img) {
  return sampleImage(img, {rain_event_id: TEST_EVENT.id, event_date_ist: TEST_EVENT.date});
}).flatten();
print('3. Five sample points (real hotspot lon/lat) and IMERG values, 31 Jul 2025 09:00-09:30 UTC:',
      sampleImage(ee.Image(testHour.first()), {}).select(['imerg_cell_id', 'sample_hotspot_id', 'sample_lat',
        'sample_lon', 'precip_rate_mm_h', 'precip_mm_30min', 'image_status']));
print('4. Test storm: rows / non-null rate values (non-null must be > 0):',
      testRows.size(), testRows.filter(ee.Filter.notNull(['precip_rate_mm_h'])).size());
print('5. Property names on a sampled row (must include ' + OUT.join(', ') + '):',
      ee.Feature(testRows.first()).propertyNames());

Export.table.toDrive({collection: eventCollection(TEST_EVENT), description: 'imerg_test_window',
  folder: FOLDER, fileNamePrefix: 'imerg_test_window_' + TEST_EVENT.id, fileFormat: 'CSV', selectors: COLS});
Export.table.toDrive({collection: mapping, description: 'imerg_hotspot_cell_mapping', folder: FOLDER,
  fileNamePrefix: 'imerg_hotspot_cell_mapping', fileFormat: 'CSV',
  selectors: ['hotspot_id', 'imerg_cell_id', 'cell_lat', 'cell_lon', 'hotspot_lat', 'hotspot_lon']});

// ------------------------------------------------------------ ALL 16 events (only after the test passes)
if (MODE === 'all') {
  var all = ee.FeatureCollection(EVENTS.map(eventCollection)).flatten();
  Export.table.toDrive({collection: all, description: 'imerg_event_halfhourly', folder: FOLDER,
    fileNamePrefix: 'imerg_event_halfhourly', fileFormat: 'CSV', selectors: COLS});
}

Map.centerObject(hotspots, 11);
Map.addLayer(ee.Image(testHour.first()).select(BAND), {min: 0, max: 20, palette: ['white', 'blue']}, 'IMERG rate (mm/h), test half-hour');
Map.addLayer(cells, {color: 'black'}, 'sampling points (1 hotspot per IMERG cell)');
Map.addLayer(hotspots, {color: 'red'}, 'hotspots', false);
