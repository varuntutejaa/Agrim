/**
 * gee_weather_extract.js
 * Phase 4: historical ERA5-Land weather for MCG waterlogging hotspots (Gurugram)
 *
 * Dataset : ECMWF/ERA5_LAND/HOURLY  (0.1 deg grid, hourly, UTC)
 * Bands   : total_precipitation_hourly (m -> mm), volumetric_soil_water_layer_1 (m3/m3, 0-7 cm)
 * Period  : 1 Jun - 30 Sep for 2023-2026, plus a 7-day lookback (25-31 May) each year
 * Points  : the 131 hotspots with geo_extraction_eligible == TRUE in hotspots_enriched_final.csv
 *
 * Extraction is done ONCE PER ERA5-LAND GRID CELL (not per hotspot). Hotspot -> cell
 * assignment uses the dataset's own native projection, so it matches the pixels sampled.
 *
 * v2 (6 Dec 2026): fixes v1 bug that produced all-null exports (grid indices were used as lon/lat).
 *
 * HOW TO RUN
 *   1. Open https://code.earthengine.google.com, paste this file, click Run.
 *   2. Check the Console: grid mapping, number of unique cells, and the image counts
 *      per export window (expected: 168 lookback hours, 720/744/744/720 for Jun-Sep).
 *   3. Open the Tasks tab and click RUN on every task. With the defaults that is 25 tasks:
 *      1 mapping + 4 years x (5 hourly windows + 1 daily QC). With CONFIG.split = 'year'
 *      it is 9 tasks. (Tip: run them all from the Console with a "run all tasks" helper, or click each.)
 *   4. Download all CSVs from Google Drive folder CONFIG.folder into one local folder,
 *      then run: python3 weather_preprocess.py --weather-dir <folder> --static hotspots_enriched_final.csv
 *
 * Nothing is gap-filled here. Masked or missing pixels export as blank cells; hours that
 * Earth Engine has not ingested yet (possible for late 2026) are simply absent and are
 * reported by the Python validator.
 */

var CONFIG = {
  years: [2023, 2024, 2025, 2026],
  seasonStart: '06-01',       // inclusive (UTC)
  seasonEnd: '10-01',         // exclusive (UTC) -> last hour exported is 30 Sep 23:00 UTC
  lookbackDays: 7,
  split: 'month',             // 'month' (5 tasks/year) or 'year' (1 task/year)
  folder: 'era5land_gurugram_hotspots',
  exportDailyCheck: true      // also export ERA5-Land DAILY_AGGR precipitation for QC
};

// ---------------------------------------------------------------- hotspots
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

// ---------------------------------------------------------------- dataset
var era5 = ee.ImageCollection('ECMWF/ERA5_LAND/HOURLY');
var RAIN = 'total_precipitation_hourly';
var SM = 'volumetric_soil_water_layer_1';
var proj = era5.first().select(RAIN).projection();   // native 0.1 deg grid
print('ERA5-Land native projection:', proj);

// ---------------------------------------------------------------- hotspot -> grid cell
// NOTE (fix, 6 Dec 2026): on this asset pixelCoordinates(proj) returns GRID INDICES of the
// cell centre (e.g. x = 2570.5, y = 615.5), not degrees. v1 of this script used them as lon/lat
// to build sampling points, so every sample was null. Now:
//   * the grid id is built from the indices (stable, unique), and the cell-centre lon/lat is
//     derived from the asset's own transform (proj.transform), not assumed;
//   * each cell is sampled at a REAL hotspot point inside it (any point in a cell returns that
//     cell's value at native resolution), so the sampling geometry is always valid.
var idx = ee.Image.pixelCoordinates(proj).rename(['grid_x', 'grid_y']);
var T = ee.List(ee.Dictionary(ee.Algorithms.Describe(proj)).get('transform'));  // [sx, 0, x0, 0, sy, y0]

var mapping = idx.reduceRegions({
  collection: hotspots,
  reducer: ee.Reducer.first(),
  crs: proj
}).map(function (f) {
  var gx = ee.Number(f.get('grid_x')), gy = ee.Number(f.get('grid_y'));
  var lon = ee.Number(T.get(2)).add(gx.multiply(ee.Number(T.get(0))));
  var lat = ee.Number(T.get(5)).add(gy.multiply(ee.Number(T.get(4))));
  var id = ee.String('G_').cat(gy.format('%.2f')).cat('_').cat(gx.format('%.2f'));
  var hp = f.geometry().coordinates();
  return f.set({
    weather_grid_id: id,
    hotspot_lon: hp.get(0), hotspot_lat: hp.get(1),
    grid_lon: lon, grid_lat: lat
  });
});

// one feature per cell, located at a real hotspot inside that cell
var cells = mapping.distinct('weather_grid_id').map(function (f) {
  return ee.Feature(f.geometry(), {
    weather_grid_id: f.get('weather_grid_id'), grid_lon: f.get('grid_lon'), grid_lat: f.get('grid_lat')
  });
});

print('Hotspots:', hotspots.size(), ' unique ERA5-Land cells:', cells.size());
print('Hotspots per cell:', mapping.aggregate_histogram('weather_grid_id'));
print('Cell centres (lon/lat must be ~77.0-77.1 E, 28.3-28.5 N):', cells.limit(5));
print('Sample check, 1 Jul 2024 00 UTC:', era5.filterDate('2024-07-01', '2024-07-01T01:00')
      .first().select([RAIN, SM]).reduceRegions({collection: cells, reducer: ee.Reducer.first(), crs: proj}));

Export.table.toDrive({
  collection: mapping,
  description: 'hotspot_grid_mapping',
  folder: CONFIG.folder,
  fileNamePrefix: 'hotspot_grid_mapping',
  fileFormat: 'CSV',
  selectors: ['hotspot_id', 'weather_grid_id', 'hotspot_lat', 'hotspot_lon', 'grid_lat', 'grid_lon']
});

// ---------------------------------------------------------------- hourly extraction
function extractWindow(start, end, label) {
  var coll = era5.filterDate(start, end).select([RAIN, SM]);
  var expectedHours = ee.Date(end).difference(ee.Date(start), 'hour');
  print(label + ' images found / expected hours:', coll.size(), expectedHours);

  var rows = coll.map(function (img) {
    var t = img.date();
    var vals = img.select(RAIN).multiply(1000).rename('rainfall_mm')        // m -> mm
                 .addBands(img.select(SM).rename('soil_moisture'));          // m3/m3
    return vals.reduceRegions({
      collection: cells,
      reducer: ee.Reducer.first(),
      crs: proj                                                              // native pixels, no resampling
    }).map(function (f) {
      return f.set({
        timestamp_utc: t.format("YYYY-MM-dd'T'HH:mm:ss'Z'", 'UTC'),
        time_ms: t.millis()
      }).setGeometry(null);
    });
  }).flatten();

  // guard: this must be > 0, otherwise do NOT start the task
  print(label + ' non-null rainfall samples (must be > 0):',
        rows.limit(500).filter(ee.Filter.notNull(['rainfall_mm'])).size());

  Export.table.toDrive({
    collection: rows,
    description: 'era5land_hourly_' + label,
    folder: CONFIG.folder,
    fileNamePrefix: 'era5land_hourly_' + label,
    fileFormat: 'CSV',
    selectors: ['weather_grid_id', 'timestamp_utc', 'time_ms', 'rainfall_mm', 'soil_moisture']
  });
}

function pad(n) { return (n < 10 ? '0' : '') + n; }

CONFIG.years.forEach(function (y) {
  var seasonStart = ee.Date(y + '-' + CONFIG.seasonStart);
  var lookStart = seasonStart.advance(-CONFIG.lookbackDays, 'day');
  var seasonEnd = ee.Date(y + '-' + CONFIG.seasonEnd);

  if (CONFIG.split === 'year') {
    extractWindow(lookStart, seasonEnd, String(y));
  } else {
    extractWindow(lookStart, seasonStart, y + '_00_lookback');
    for (var m = 6; m <= 9; m++) {
      extractWindow(ee.Date(y + '-' + pad(m) + '-01'), ee.Date(y + '-' + pad(m + 1) + '-01'),
                    y + '_' + pad(m));
    }
  }

  // ------------------------------------------------------------ optional daily QC export
  if (CONFIG.exportDailyCheck) {
    var daily = ee.ImageCollection('ECMWF/ERA5_LAND/DAILY_AGGR')
      .filterDate(lookStart, seasonEnd).select('total_precipitation_sum');
    var drows = daily.map(function (img) {
      var t = img.date();
      return img.multiply(1000).rename('daily_rainfall_mm').reduceRegions({
        collection: cells, reducer: ee.Reducer.first(), crs: proj
      }).map(function (f) {
        return f.set({date_utc: t.format('YYYY-MM-dd', 'UTC')}).setGeometry(null);
      });
    }).flatten();
    Export.table.toDrive({
      collection: drows,
      description: 'era5land_daily_check_' + y,
      folder: CONFIG.folder,
      fileNamePrefix: 'era5land_daily_check_' + y,
      fileFormat: 'CSV',
      selectors: ['weather_grid_id', 'date_utc', 'daily_rainfall_mm']
    });
  }
});

// ---------------------------------------------------------------- map
Map.centerObject(hotspots, 11);
Map.addLayer(era5.filterDate('2024-07-01', '2024-07-02').select(RAIN).sum().multiply(1000),
             {min: 0, max: 50, palette: ['white', 'blue']}, 'ERA5-Land rain 1 Jul 2024 (mm)', false);
Map.addLayer(cells, {color: 'black'}, 'ERA5-Land cell centres');
Map.addLayer(hotspots, {color: 'red'}, 'hotspots');
