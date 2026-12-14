# CCKP Extreme Precipitation Data Extractor

<img src="assets/app_icon.png" alt="App icon" width="72" align="right">

A Windows desktop application for extracting extreme-precipitation indicators
(e.g. Rx1day, Rx5day) from the World Bank Climate Change Knowledge Portal (CCKP)
extremes dataset, for a whole country or a sub-national region. Results can be
viewed as tables and charts and exported to CSV or PNG.

![Main window](docs/images/window_tour.png)

## Download

**[⬇ Download the latest version for Windows](https://github.com/xuantinhsea/CCKP-Extreme-Precipitation-Data-Extractor/releases/latest)**

On the release page, choose `CCKP_Extractor_v…_Windows_x64.zip`: the program
with the user manual and examples. No Python installation is needed. Unzip it,
add the CCKP data (see [Data](#data)) and run `CCKP_Extractor.exe`.

## Features

- Pick a country and a national or sub-national region.
- Choose the indicator, output type (climatology or time series), resolution,
  percentiles and variables (return levels, future return periods, change factors, …).
- Review the results in long or wide tables with a quick filter.
- Plot climatology bar charts with 10–90 % ranges, and time series with smoothing.
- Export tables to CSV and charts to PNG.

## Requirements

- Windows (tested on Windows 11)
- Python 3 (developed and tested with Python 3.13)
- The packages in [requirements.txt](requirements.txt):

```bat
python -m pip install -r requirements.txt
```

## Data

The program reads the CCKP extremes dataset (`extremesdata.tar`, about 1 GB).
It is too large for the repository itself, so it is a separate download:

**[⬇ Download the CCKP extremes dataset](https://github.com/xuantinhsea/CCKP-Extreme-Precipitation-Data-Extractor/releases/tag/data-cckp-extremes)**

Unpack it so that a folder named `extremesdata` sits next to `CCKP_Extractor.exe`
(or next to `cckp_gui.py` when running from source), or point the program to it
with **File → Choose data folder…**. The data comes from the World Bank Climate
Change Knowledge Portal; see the download page for its source and licence.

## Run

```bat
python cckp_gui.py
```

## Build the Windows program

```bat
python -m pip install pyinstaller
build_exe.bat           :: folder version  -> dist\CCKP_Extractor\
build_exe.bat onefile   :: single .exe     -> dist\CCKP_Extractor_onefile\
```

The build copies the user manual and the example files next to the program.

## Documentation and examples

- User manual: [PDF](docs/CCKP_Extractor_User_Manual.pdf) ·
  [HTML](docs/CCKP_Extractor_User_Manual.html)
- Worked examples (Philippines, Region II – Cagayan Valley, Rx1day):
  [examples/](examples/)

## License

Released under the [MIT License](LICENSE).

The CCKP dataset, and the example outputs derived from it, are not covered by
this licence; they remain subject to the World Bank's terms for the Climate
Change Knowledge Portal.

## Developer

Developed by **Nguyen Xuan Tinh (PhD)**  
Nippon Koei Co.,Ltd. Water Resources & Energy Dept.  
〒102-8539: 5-4 Kojimachi, Chiyoda-ku, Tokyo, JAPAN  
E-Mail: xuantinhsea@gmail.com  
URL: https://www.n-koei.co.jp/consulting/english/
