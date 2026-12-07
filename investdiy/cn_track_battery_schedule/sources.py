"""Reviewed article locations. Observations are extracted from the publications at update time."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Report:
    month: str
    published: str
    source: str
    url: str


EASTMONEY = "https://caifuhao.eastmoney.com/news/"
SINA_TD = "https://cj.sina.com.cn/articles/view/7504351895/"
SINA_TD_PREFIXES = (SINA_TD, "https://c.sina.com.cn/article/7504351895/")
TD_FEED = "https://search.cj.sina.cn/news/get_list_by_vuid"

SINA_ROLL = "https://finance.sina.com.cn/roll/"
SUMMER_REVIEW = "https://finance.sina.com.cn/wm/2025-10-22/doc-infuuprm0306767.shtml"

MARKET_REPORTS = (
    Report("2025-01", "2025-01-14", "td", EASTMONEY + "20250114144646919311280"),
    Report("2025-02", "2025-02-06", "gdbattery", SINA_ROLL + "2025-02-06/doc-ineipxuw1491913.shtml"),
    Report("2025-03", "2025-03-04", "gdbattery", SINA_ROLL + "2025-03-04/doc-inennutf9743064.shtml"),
    Report("2025-04", "2025-03-27", "survey_repost", "https://xueqiu.com/3002072056/329165611"),
    Report("2025-05", "2025-04-29", "survey_repost", "https://xueqiu.com/1334287437/333559186"),
    *(Report(f"2025-{month:02d}", "2025-10-22", "tiger", SUMMER_REVIEW) for month in (6, 7, 8)),
    Report("2025-09", "2025-09-02", "gdbattery", "https://finance.sina.cn/2025-09-02/detail-infpccsz6745453.d.html"),
    Report("2025-10", "2025-09-26", "gdbattery", SINA_ROLL + "2025-09-26/doc-infrvnmp6437000.shtml"),
    Report("2025-11", "2025-11-04", "td", EASTMONEY + "20251104135104420638020"),
    Report("2025-12", "2025-12-03", "td", EASTMONEY + "20251203134827751897280"),
    Report("2026-01", "2025-12-25", "td", "https://xueqiu.com/4964213805/367617350"),
    Report("2026-01", "2026-01-21", "aijian", "https://stock.stockstar.com/JC2026012100022077.shtml"),
    Report("2026-02", "2026-01-28", "td", EASTMONEY + "20260128160417363880780"),
    Report("2026-03", "2026-02-28", "td", EASTMONEY + "20260228160153277372640"),
    Report("2026-04", "2026-03-25", "td", EASTMONEY + "20260325150125576556700"),
    Report("2026-05", "2026-05-07", "cls", "https://cj.sina.com.cn/articles/view/2868676035/aafc85c302001qiji"),
    Report("2026-06", "2026-05-26", "td", EASTMONEY + "20260526102619313618470"),
    Report("2026-07", "2026-06-25", "hicend", "https://finance.sina.com.cn/wm/2026-06-25/doc-inieqsme2545580.shtml"),
    Report("2026-07", "2026-06-26", "mysteel", "https://news.mysteel.com/a/26062520/1CA773DD082238E8.html"),
    Report("2026-08", "2026-07-24", "td", SINA_TD + "1bf4b529700102pnyo"),
    Report("2026-09", "2026-08-26", "td", SINA_TD + "1bf4b529700102qmv8"),
    Report("2026-10", "2026-09-24", "td", SINA_TD + "1bf4b529700102rc1g"),
    Report("2026-11", "2026-10-23", "td", SINA_TD + "1bf4b529700102rrpq"),
)

# The company is named in each of these reports. Anonymous producer rankings are ambiguous.
CATL_REPORTS = (
    Report("2025-01", "2024-12-08", "datayes", "https://m-robo.datayes.com/feed/detail?id=446338"),
    *(Report(f"2026-{month:02d}", "2026-03-25", "xq_survey", "https://xueqiu.com/9265667347/380971967")
      for month in (2, 3, 4)),
    Report("2026-05", "2026-05-27", "caiwen", "https://finance.sina.com.cn/jjxw/2026-05-27/doc-inhzikrs0815512.shtml"),
    *(Report(f"2026-{month:02d}", "2026-08-18", "citi_ze", EASTMONEY + "20260818163314756031410")
      for month in range(7, 12)),
    Report("2026-10", "2026-10-07", "soochow", "https://www.jiuyangongshe.com/a/febd6272e7aa46fd8ae96c27c215bd22"),
    Report("2026-11", "2026-11-22", "autosupplier", "https://www.qcgys.com/show_article-97125.html"),
)

CATL_FOLLOWUPS = (
    Report("2026-09", "2026-09-18", "guandian", "https://www.guandian.cn/article/20260918/603598.html"),
    Report("2026-10", "2026-10-16", "timeweekly", "https://finance.sina.com.cn/jjxw/2026-10-16/doc-inivmazr8330052.shtml"),
)

# The July report gives July and August together in Figure 1.
CITI_A_REPORT = Report("2026-07", "2026-07-29", "citi_a",
                       "https://finance.sina.com.cn/stock/hkstock/marketalerts/2026-07-29/doc-inikmump1707351.shtml")

# Live feeds for CABIA monthly battery statistics (via CnEVPost) and CNESA monthly storage installations.
CNEVPOST_POSTS = "https://cnevpost.com/wp-json/wp/v2/posts"
CNESA_BASE = "https://www.cnesa.org"
CNESA_FEED = CNESA_BASE + "/information/"

# Reviewed Chinese reprints of CABIA monthly releases covering 2025-01 to 2026-02 power & storage sales.
# From 2026-03 onward, CnEVPost monthly CABIA posts also include power and storage sales alongside tables.
CABIA_SALES_REPORTS = (
    Report("2025-01", "2025-02-17", "cabia",
           "https://finance.sina.com.cn/stock/hkstock/hkstocknews/2025-02-17/doc-inekurty3846731.shtml"),
    Report("2025-02", "2025-03-11", "cabia", "https://www.ne-time.cn/web/article/35434"),
    Report("2025-03", "2025-04-11", "cabia",
           "https://finance.sina.com.cn/stock/hkstock/ggscyd/2025-04-11/doc-inesusvx2583843.shtml"),
    Report("2025-04", "2025-05-13", "cabia", "https://www.ne-time.cn/web/article/35873"),
    Report("2025-05", "2025-06-11", "cabia", "https://www.ne-time.cn/web/article/36049"),
    Report("2025-06", "2025-07-10", "cabia", "https://www.ne-time.cn/web/article/36245"),
    Report("2025-07", "2025-08-12", "cabia", "https://auto.jgvogel.cn/c1539350.shtml"),
    Report("2025-08", "2025-09-11", "cabia", "https://www.360estorage.com/151051.html"),
    Report("2025-09", "2025-10-15", "cabia", "https://www.guancha.cn/economy/2025_10_15_793342.shtml"),
    Report("2025-10", "2025-11-12", "cabia", "https://www.ithome.com/0/896/862.htm"),
    Report("2025-11", "2025-12-15", "cabia", "https://m.gasgoo.com/news/70438911.html"),
    Report("2025-12", "2026-01-16", "cabia", "https://www.ithome.com/0/913/849.htm"),
    Report("2026-01", "2026-02-11", "cabia",
           "https://finance.sina.com.cn/stock/hkstock/hkstocknews/2026-02-11/doc-inhmmvza3660697.shtml"),
    Report("2026-02", "2026-03-12", "cabia",
           "https://finance.sina.com.cn/tech/digi/2026-03-12/doc-inhqtqkp4776888.shtml"),
)

# Official CNESA DataLink monthly reports of newly commissioned new energy storage capacity in China.
# Months where CNESA published quarterly/semiannual summaries rather than a standalone monthly total stay blank.
CNESA_DETAIL = CNESA_BASE + "/information/detail/?"
CNESA_INSTALL_REPORTS = (
    Report("2025-05", "2025-06-09", "cnesa", CNESA_DETAIL + "column_id=2&id=7119"),
    Report("2025-06", "2025-07-08", "cnesa", CNESA_DETAIL + "column_id=2&id=7164"),
    Report("2025-07", "2025-08-28", "cnesa", CNESA_DETAIL + "column_id=58&id=7366"),
    Report("2025-08", "2025-09-16", "cnesa", CNESA_DETAIL + "column_id=58&id=7432"),
    Report("2025-09", "2025-10-11", "cnesa", CNESA_DETAIL + "column_id=1&id=7511"),
    Report("2025-10", "2025-11-11", "cnesa", CNESA_DETAIL + "column_id=1&id=7614"),
    Report("2025-11", "2025-12-22", "cnesa", CNESA_DETAIL + "column_id=2&id=7694"),
    Report("2026-01", "2026-02-24", "cnesa", CNESA_DETAIL + "column_id=2&id=7874"),
    Report("2026-03", "2026-04-24", "cnesa", CNESA_DETAIL + "column_id=58&id=7976"),
    Report("2026-04", "2026-05-25", "cnesa", CNESA_DETAIL + "column_id=58&id=8092"),
    Report("2026-05", "2026-06-16", "cnesa", CNESA_DETAIL + "column_id=58&id=8184"),
    Report("2026-06", "2026-07-20", "cnesa", CNESA_DETAIL + "column_id=58&id=8319"),
    Report("2026-07", "2026-08-14", "cnesa", CNESA_DETAIL + "column_id=58&id=8431"),
    Report("2026-08", "2026-09-17", "cnesa", CNESA_DETAIL + "column_id=58&id=8600"),
    Report("2026-09", "2026-10-14", "cnesa", CNESA_DETAIL + "column_id=58&id=8681"),
    Report("2026-10", "2026-11-25", "cnesa", CNESA_DETAIL + "column_id=58&id=8839"),
)

# Monthly reports citing CABIA commercial-vehicle domestic power battery installations.
CV_INSTALL_REPORTS = (
    Report("2026-03", "2026-05-06", "cabia_cv", "https://chejiahao.m.autohome.com.cn/info/25427396"),
    Report("2026-04", "2026-05-14", "cabia_cv", "https://chejiahao.m.autohome.com.cn/info/25484040"),
    Report("2026-05", "2026-06-13", "cabia_cv", "https://www.163.com/dy/article/KVAV9G7M05568W0A.html"),
    Report("2026-06", "2026-07-22", "cabia_cv", "https://caifuhao.eastmoney.com/news/20260722111655580611190"),
    Report("2026-07", "2026-08-22", "cabia_cv", "https://chejiahao.m.autohome.com.cn/info/26257142"),
    Report("2026-08", "2026-09-18", "cabia_cv", "https://c.m.163.com/news/a/L746VRP20527RT9S.html"),
    Report("2026-09", "2026-11-05", "cabia_cv", "https://m.ne21.com/news/show-232284.html"),
    Report("2026-10", "2026-11-24", "cabia_cv",
           "https://finance.sina.com.cn/roll/2026-11-24/doc-inizvkmk9020329.shtml"),
)
