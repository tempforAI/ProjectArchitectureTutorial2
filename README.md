# 架构怎么选 · 第二版连贯语音修订

**[完整课程：42 集，共 3 小时 35 分 10 秒](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/27c126d31f4bd4c80d33368245abcd3e350ad584)** · [先看 2.5：老 ERP 为什么不能直接读 JSON？](https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/27c126d31f4bd4c80d33368245abcd3e350ad584/videos/ch02-05-soa-esb/ch02-05-soa-esb.mp4) · [5.1：CAP 和 BASE 到底在说什么？](https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/27c126d31f4bd4c80d33368245abcd3e350ad584/videos/ch05-01-cap-base/ch05-01-cap-base.mp4) · [6.1：两单争最后一副耳机](https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/27c126d31f4bd4c80d33368245abcd3e350ad584/videos/ch06-01-day-one-monolith/ch06-01-day-one-monolith.mp4)

这套课保留了原版的 42 个主题，以及上一完整版讲足的背景、因果、例子和取舍。这次把旁白从逐条字幕拼接改成按意思连贯讲述的 514 个段落，使用实际试听选定的 ERP 片段所用的普通话声线，不为追旧时长删掉解释或统一加速。2,225 条原字幕和动画按实际音轨重新对齐。

目标不是教你背更多名字，而是下次有人说“这里得上微服务”时，你知道该先问什么。

## 举个例子：订单怎么和老库存系统说上话？

顾客买了两台电饭煲。订单已经写好，柜台却不能立刻答应发货：仓库里还有没有两台？老库存系统得先回话。

订单系统把商品编号和数量装进 JSON；仓库门口那个旧接口，只收合同约好的 SOAP 消息。两边要说的都是“给这件商品留两台”，只是表单和递交规矩不同。**XML 是写表单的方法，SOAP 是用 XML 包起消息的一套规矩。** 这描述的是仓库的对外接口，不是说它在数据库里也用 XML 存库存。

让中间的一站翻译并转交，订单就不用自己学会每个旧接口。可这也把很多订单的路汇到了一处：如果这站堵住，不只一笔业务会等。只有两个稳定的系统，用一小段适配代码就能办到，未必值得先搭一整条总线。

这就是这套课讲架构的方式：**先看事情卡在哪儿，再画清楚谁做什么，最后问这份复杂度值不值。**

## 版本与材料

- [本次完整连贯语音版](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/27c126d31f4bd4c80d33368245abcd3e350ad584)：42 集配音视频、2,225 条字幕、42 篇图文，另附逐段时标和机器验收记录。
- [上一完整扩稿版](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/d1c9c67d1fea17729c4fd6e0143929a6aa4e228a)（42 集，约 3 小时 5 分钟）保留。
- [前一精简版](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/bbb24f6b5c096088831f3a0d3e84534f01f266b9)（42 集，71 分 47 秒）保留。
- [原版目录、图文和可运行例子](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/1f9e492ddf603499b701d7b5c8834b1b366a485a)按固定版本保留；本仓库不修改原仓。

[公开验收记录](https://github.com/tempforAI/ProjectArchitectureTutorial2/actions/runs/53225545828)：从公开版本重新下载并逐件核验 336 个媒体及检查文件、42 篇原图文，完整解码 42 集音画。旁白仍为合成声音；机器识别、声学和同步检查不等于真人逐句试听。个别普通话近音和混合英文术语在机器识别中仍有分歧，勿把自动检验当成绝对发音保证。
