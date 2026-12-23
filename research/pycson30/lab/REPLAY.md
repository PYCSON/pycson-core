# PYCSON 3.8 · 离线复核

首选在新目录解压。Python 3.10+。当前目录包含 report38.py 和 app 子目录。
PYCSON_38.html 是公开市场实验，独立于私人采集文件。包内没有个人密钥。建议在副本中复算，脚本会改写中间结果。
快速检查运行下列两条命令。复算后的报告应与原文一致。

    python verify38.py
    python report38.py rebuilt.html

需要完整重搜时，按以下顺序执行。容量计算需要 NumPy 和 SciPy，其余仅用标准库。

    python public38.py pulse ahead final38 hold38
    python shortfall38.py pulse ahead final38 hold38
    python radar38.py pulse
    python diff38.py ahead -
    python diff38.py final38 -
    python diff38.py hold38 -
    python pairtest38.py ahead final38 hold38
    python scale38.py pulse
    python cut38.py
    python report38.py rebuilt.html

公共实验从压缩的去标识逐件 TSV、每组报价和初始组到各后续组的编号对应表开始。未附上游原始订单、检视链接、身份和原挂单编号，因此不能重新下载或复建市场原始状态。每组的 .gz 文件包含源时间、数量和定价代理。TSV 的四列为组内编号、带外观名称、千分之一美元价格、磨损。map 文件的 to 向量中 0 表示未匹配。两个来源的时间可能不同。

pulse、ahead、final38、hold38 为四组。one 去除原件，line 排除整款，away 排除整系列，all 允许原件。所有比较均禁用可产出 Tec-9 的系列。首组原始 eval 的 line 最优候选不含目标系列，旧结果省去了 away 冗余计算，重算会明确写入该项。独立比较数值，勿按 gzip 文件时间或压缩后哈希判断是否同一结果。freeze38.sha 为原八档单件观察清单的生成时校验值，相对路径去掉 lab/ 即为本包文件。双件规则与监控分散化是事后分析。

对个人采集的复核请使用另发的 PYCSON_3_8_Windows.zip 第一项。研究重放包只为复现市场实验。历史辅助模块的独立入口不属于本次流程。
