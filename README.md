# 架构怎么选 · 讲给人听的修订版

**[完整成片目录：42 集，共 71 分 47 秒](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/bbb24f6b5c096088831f3a0d3e84534f01f266b9)** · [先看 2.5：老 ERP 为什么不能直接读 JSON？](https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/bbb24f6b5c096088831f3a0d3e84534f01f266b9/videos/ch02-05-soa-esb/ch02-05-soa-esb.mp4) · [试看 6.1：两单争最后一副耳机](https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/bbb24f6b5c096088831f3a0d3e84534f01f266b9/videos/ch06-01-day-one-monolith/ch06-01-day-one-monolith.mp4)

这套课留着[原版](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/1f9e492ddf603499b701d7b5c8834b1b366a485a)的 42 个主题，把镜头、旁白和字幕重新做一遍。目标不是教你背更多名字，而是下次有人说“这里得上微服务”时，你知道该先问什么。

## 举个例子：订单怎么和老库存系统说上话？

顾客买了两台电饭煲。订单已经写好，柜台却不能立刻答应发货：仓库里还有没有两台？老库存系统得先回话。

订单系统把商品编号和数量装进 JSON；仓库门口那个旧接口，只收合同约好的 SOAP 消息。两边要说的都是“给这件商品留两台”，只是表单和递交规矩不同。**XML 是写表单的方法，SOAP 是用 XML 包起消息的一套规矩。** 这描述的是仓库的对外接口，不是说它在数据库里也用 XML 存库存。

让中间的一站翻译并转交，订单就不用自己学会每个旧接口。可这也把很多订单的路汇到了一处：如果这站堵住，不只一笔业务会等。只有两个稳定的系统，用一小段适配代码就能办到，未必值得先搭一整条总线。

这就是这套课讲架构的方式：**先看事情卡在哪儿，再画清楚谁做什么，最后问这份复杂度值不值。**

## 版本与材料

- [原版目录、图文和可运行例子](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/1f9e492ddf603499b701d7b5c8834b1b366a485a)按固定版本保留；本仓库不修改原仓。
- 逐集交付配音视频、字幕和配套图解。旁白是合成声音，不冒充真人录音。成片、时长和验收以实际发布记录为准。
- 42 集成片和 973 条同步字幕均已发布。视频和声音已经解码核验，也检查过词音和关键画面；这些机器与画面检查不等于真人逐句试听。手机横屏更容易看清图里的小字。
