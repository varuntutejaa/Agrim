# IMERG preprocessing report

- imerg_halfhourly_2023_00_lookback.csv      rows  1680/1680  cells 5  non-null  1680  status {'permanent': 1680}
- imerg_halfhourly_2023_06.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2023_07.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2023_08.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2023_09.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2024_00_lookback.csv      rows  1680/1680  cells 5  non-null  1680  status {'permanent': 1680}
- imerg_halfhourly_2024_06.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2024_07.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2024_08.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2024_09.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2025_00_lookback.csv      rows  1680/1680  cells 5  non-null  1680  status {'permanent': 1680}
- imerg_halfhourly_2025_06.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2025_07.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2025_08.csv               rows  7440/7440  cells 5  non-null  7440  status {'permanent': 7440}
- imerg_halfhourly_2025_09.csv               rows  7200/7200  cells 5  non-null  7200  status {'permanent': 7200}
- imerg_halfhourly_2026_00_lookback.csv      rows  1680/1680  cells 5  non-null  1680  status {'provisional': 1680}
- imerg_halfhourly_2026_06.csv               rows  7200/7200  cells 5  non-null  7200  status {'provisional': 7200}
- imerg_halfhourly_2026_07.csv               rows  7440/7440  cells 5  non-null  7440  status {'provisional': 7440}
- imerg_halfhourly_2026_08.csv               rows  7440/7440  cells 5  non-null  7440  status {'provisional': 7440}
- imerg_halfhourly_2026_09.csv               rows  7200/7200  cells 5  non-null  7200  status {'provisional': 7200}
- total rows 123,840 (expected 123,840 for 4 full years)
- interval != 30 min: 0; start not on :00/:30: 0; time_ms mismatches: 0
- mm_30min == 0.5 x rate: max abs diff 3.55e-15
- half-hours expected 123,840; missing 0; negative 0; > 250.0 mm/h 0; provisional 30,960
- hourly cell rows 61,920; hours with any missing half-hour: 0
- completeness by cell/year (% hours complete):
y                  2023   2024   2025   2026
imerg_cell_id                               
I_614.50_2570.50  100.0  100.0  100.0  100.0
I_615.50_2569.50  100.0  100.0  100.0  100.0
I_615.50_2570.50  100.0  100.0  100.0  100.0
I_615.50_2571.50  100.0  100.0  100.0  100.0
I_616.50_2570.50  100.0  100.0  100.0  100.0
- provisional share by year: {2023: 0.0, 2024: 0.0, 2025: 0.0, 2026: 1.0}
- leakage test passed on 150 random cell-hours (features unchanged when later data are removed)
- hotspots 131 -> 5 IMERG cells x 5 ERA5 cells = 13 weather units
- unit-hour rows 152,256 (expected 13 units x 2,928 h x 4 years = 152,256)
- data_flag counts: {'ok': 114192, 'imerg_provisional': 38064}
- season rainfall per IMERG cell and year (mm, Jun-Sep):
y                  2023   2024   2025   2026
imerg_cell_id                               
I_614.50_2570.50  485.0  621.0  760.0  497.0
I_615.50_2569.50  440.0  678.0  764.0  445.0
I_615.50_2570.50  478.0  629.0  783.0  494.0
I_615.50_2571.50  502.0  644.0  798.0  469.0
I_616.50_2570.50  466.0  664.0  786.0  500.0
