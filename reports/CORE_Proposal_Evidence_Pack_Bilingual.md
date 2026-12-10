# CORE Community Load Intelligence and Microgrid Surrogate / CORE 社区负荷智能与微电网代理模型

## Executive result / 核心结论

The demonstrator combines public measured household data, deterministic 15-minute community-microgrid simulation, and a multi-output neural surrogate. Numerical truth is never supplied by the language model. / 本演示把公开实测家庭数据、确定性 15 分钟社区微电网仿真和多输出神经网络代理结合起来；语言模型不提供数值真值。

## Learned habits / 学习得到的用户习惯

- A1: overnight-heavy / charging-like / 夜间高负荷／充电型; n=17, peak=0:00, load factor=0.484, weekend/weekday=1.051.
- A2: sharp evening peak / 尖锐晚峰型; n=230, peak=19:00, load factor=0.493, weekend/weekday=1.082.
- A3: high-load-factor steady / 高负荷率平稳型; n=145, peak=19:00, load factor=0.653, weekend/weekday=1.049.
- A4: balanced evening shoulder / 平衡晚峰型; n=382, peak=20:00, load factor=0.573, weekend/weekday=1.081.

## Surrogate result / 代理模型结果

8,000 synthetic physics cases; 6,400 training and 1,600 test. Measured speedup: 84.5×. / 共 8,000 个合成物理工况，6,400 个训练、1,600 个测试；实测速率提升 84.5 倍。

## Figure 1. Public measured-data scope / 公开实测数据范围

![Figure 1](figures/Fig01_public_dataset_scope.png)

512 London households were selected deterministically from the 4,443-column 2013 release, all 300 Ausgrid solar homes were analyzed, and the UCI household was retained as a long-duration case study. The bars report analyzed homes, not the full discoverable corpus.

伦敦数据从 4,443 户中按固定间隔选择 512 户；Ausgrid 使用全部 300 户；UCI 单户作为长周期案例。柱形数量表示本次实际分析样本，不等同于公开数据全集。

## Figure 2. Cross-dataset mean daily profiles / 跨数据集平均日曲线

![Figure 2](figures/Fig02_dataset_mean_profiles.png)

Hourly energy shares reveal a common evening peak, with regional and metering differences in overnight and daytime use. Curves are normalized, so they compare timing rather than absolute consumption.

小时电量占比显示各数据集普遍存在晚峰，但夜间和日间比例不同。曲线已归一化，比较的是用电时序而非绝对用电量。

## Figure 3. Neural load-shape embedding / 神经网络负荷形态嵌入

![Figure 3](figures/Fig03_neural_embedding.png)

A 24-18-6-18-24 MLP autoencoder compresses each 24-hour profile to six latent variables; PCA displays the first two latent directions. Held-out reconstruction MAE is 0.00349 and R² is 0.790.

24-18-6-18-24 的 MLP 自编码器把 24 小时曲线压缩为 6 维潜变量，再用 PCA 显示前两维。测试集重构 MAE 为 0.00349，R² 为 0.790。

## Figure 4. Four proposal-ready load archetypes / 四类可用于提案的负荷原型

![Figure 4](figures/Fig04_learned_archetypes.png)

After shape quality control, 774 community households form four interpretable candidate archetypes: overnight-heavy, sharp evening peak, high-load-factor steady, and balanced evening shoulder. K=4 is an explicit interpretability constraint; the unconstrained silhouette optimum is K=2.

经曲线质量控制后，774 户形成四个候选原型：夜间高负荷、尖锐晚峰、高负荷率平稳、平衡晚峰。K=4 是为了提案可解释性设置的约束；仅按 silhouette 的最优值为 K=2。

## Figure 5. Household load-shape atlas / 家庭负荷形态图谱

![Figure 5](figures/Fig05_load_shape_heatmap.png)

Each row is a QC-passed household and each column is an hour. Ordering by archetype makes within-group variability visible instead of hiding it behind a single average profile.

每行代表一户通过质量控制的家庭，每列代表一个小时；按原型排序可显示组内差异，避免平均曲线掩盖个体变化。

## Figure 6. Relative behavioral signatures / 相对行为特征

![Figure 6](figures/Fig06_archetype_radar.png)

The radar chart compares min-max-scaled archetype means for load factor and four time-of-day shares. It is a relative comparison; radial values are not physical units.

雷达图比较负荷率及早、日、晚、夜四时段占比的原型均值，并做了最小—最大归一化；径向数值不是物理单位。

## Figure 7. Peak-hour distribution / 峰值时段分布

![Figure 7](figures/Fig07_peak_hour_distribution.png)

Most household peaks occur around 18:00–21:00, while smaller morning and overnight groups remain visible. This supports testing both evening peak shaving and night-charging controls.

大多数家庭峰值位于 18:00–21:00，同时存在较小的早峰和夜间高负荷群体，因此仿真同时测试晚峰削减和夜间充电控制。

## Figure 8. Weekday versus weekend / 工作日与周末差异

![Figure 8](figures/Fig08_weekday_weekend_ratio.png)

Median weekend-to-weekday energy ratios are slightly above one for both community datasets, but outliers are substantial. A single fixed weekend multiplier cannot represent every household.

两套社区数据的周末／工作日用电比中位数略高于 1，但离群值明显；因此不能用一个固定周末系数代表所有用户。

## Figure 9. Daily energy and load factor / 日用电量与负荷率

![Figure 9](figures/Fig09_energy_load_factor.png)

The scatter separates energy magnitude from shape utilization. Load factor varies widely at similar daily energy, motivating both scale and archetype inputs in the community simulator.

散点图把用电规模与负荷形态利用率分开；相近日用电量下负荷率仍差异显著，因此社区模型同时输入规模和原型。

## Figure 10. Night-load screening signature / 夜间负荷筛查特征

![Figure 10](figures/Fig10_night_load_signature.png)

17.0% of Ausgrid and 13.9% of London homes exceed the pooled 85th-percentile night-share threshold. This is an EV-like or controlled-load screening indicator, not appliance identification.

Ausgrid 有 17.0%、伦敦有 13.9% 的家庭超过合并样本夜间占比第 85 百分位。该指标只能筛查类 EV／受控负荷特征，不能识别具体设备。

## Figure 11. Temperature sensitivity case study / 温度敏感性案例

![Figure 11](figures/Fig11_temperature_response.png)

The UCI household was joined to 34,168 concurrent Open-Meteo hourly temperatures. Piecewise OLS with hour and weekend controls estimates +0.041 kW/°C below 16°C and −0.110 kW/°C above 24°C. This single-home estimate is not a population coefficient.

UCI 单户负荷与 34,168 条 Open-Meteo 同期逐小时温度匹配。控制小时和周末后，分段 OLS 得到低于 16°C 时 +0.041 kW/°C，高于 24°C 时 −0.110 kW/°C。该结果仅是单户案例，不能外推为群体系数。

## Figure 12. Robust anomaly days / 稳健异常日期

![Figure 12](figures/Fig12_anomaly_days.png)

The twelve highest daily robust scores use a 31-day rolling median and MAD baseline. They identify dates for review, not causes; occupancy, holidays, sensors, or unusual appliances may all explain them.

用 31 天滚动中位数和 MAD 得到稳健异常分数，并显示最高的 12 天。图只指出需要复核的日期，不判断原因；入住变化、节假日、传感器或特殊电器都可能造成异常。

## Figure 13. Community microgrid architecture / 社区微电网架构

![Figure 13](figures/Fig13_community_microgrid_architecture.png)

This is the executed Python model architecture and a Simulink-equivalent specification: four learned household archetypes, PV, BESS, fuel cell, diesel, grid, outage and tariff signals. It is not an actual Simulink screenshot; local MATLAB licensing errors 5202/5201 prevented .slx execution during this delivery.

该图是已执行 Python 模型的架构，也是 Simulink 等价规格：四类家庭负荷、PV、电池、燃料电池、柴油机、电网、停电和电价信号。它不是实际 Simulink 截图；本次交付因 MATLAB 许可证错误 5202/5201 未能执行 .slx。

## Figure 14. Representative physical dispatch / 典型物理调度

![Figure 14](figures/Fig14_representative_dispatch.png)

The deterministic 15-minute solver runs a 12-home system through a 17:00–22:00 grid outage. The trace distinguishes load, PV, grid, fuel cell and diesel power; all values come from energy-balance simulation.

确定性 15 分钟求解器对 12 户系统执行 17:00–22:00 停电工况；曲线区分负荷、PV、电网、燃料电池和柴油机功率，全部数值来自能量平衡仿真。

## Figure 15. Supply mix / 供应构成

![Figure 15](figures/Fig15_supply_mix.png)

Stacked supply shows when PV and fuel cell cover the community load and when storage, diesel or grid support would be required. The dark line is demand; colored areas are simulated supply components.

堆叠区域显示 PV、燃料电池以及储能、柴油机和电网对社区负荷的供给时段；深色曲线为需求，彩色区域为物理仿真供给。

## Figure 16. Battery SOC and outage resilience / 电池 SOC 与停电韧性

![Figure 16](figures/Fig16_outage_resilience.png)

State of charge is constrained by power, energy, efficiency and reserve limits. Unserved load remains zero in this representative case, showing feasibility for this parameter set only, not a universal resilience guarantee.

SOC 受功率、容量、效率和备用下限约束。该代表工况未出现未供电，说明此组参数可行，但不代表所有工况都能保证韧性。

## Figure 17. Operating-condition comparison / 运行工况对比

![Figure 17](figures/Fig17_scenario_comparison.png)

Four deterministic cases compare grid-connected, five-hour outage, expanded PV/BESS, and low-carbon backup modes on cost, unserved energy and CO2. These values are scenario-specific physical results.

四个确定性工况比较并网、5 小时停电、扩容 PV／电池和低碳备用模式的成本、未供电和 CO2；数值均为特定参数下的物理结果。

## Figure 18. Surrogate training curve / 代理模型训练曲线

![Figure 18](figures/Fig18_surrogate_training_curve.png)

The multi-output MLP reached early stopping after 86 iterations. The falling scaled validation-compatible loss supports convergence but does not by itself establish accuracy; held-out metrics are required.

多输出 MLP 在 86 次迭代后触发早停。缩放损失下降说明训练趋于稳定，但不能单独证明准确性，必须结合独立测试集指标。

## Figure 19. Held-out R² by output / 各输出测试集 R²

![Figure 19](figures/Fig19_surrogate_r2.png)

The 1,600-case test split yields R² from 0.800 to 0.956. Grid import, peak import, cost, renewable fraction, fuel-cell energy, hydrogen and CO2 exceed 0.90; discontinuous backup and battery-throughput outputs are harder.

1,600 个测试工况的 R² 为 0.800–0.956。购电、峰值、成本、可再生占比、燃料电池能量、氢耗和 CO2 均超过 0.90；具有离散启停特征的备用电源和电池吞吐量更难近似。

## Figure 20. Physics truth versus neural prediction / 物理真值与神经网络预测

![Figure 20](figures/Fig20_surrogate_parity.png)

Parity plots compare deterministic simulation truth on the x-axis with neural estimates on the y-axis. Dispersion grows near rare outage and curtailment regimes, so critical decisions must be re-run with physics.

一致性图横轴为确定性物理真值，纵轴为神经网络估计。稀有停电和弃能区域离散更大，因此关键决策必须回到物理模型复核。

## Figure 21. Prediction residuals / 预测残差

![Figure 21](figures/Fig21_surrogate_residuals.png)

Residual histograms expose bias and heavy tails that a single R² value can hide. Errors center near zero for major outputs, while unserved energy retains a long-tail risk.

残差直方图揭示 R² 可能掩盖的偏差和长尾。主要输出误差集中于零附近，但未供电量仍存在长尾风险。

## Figure 22. Measured speedup / 实测速率提升

![Figure 22](figures/Fig22_surrogate_speedup.png)

On this computer, 600 cases ran at 1,095 physics cases/s and 92,608 surrogate cases/s, an 84.5× measured speedup. This benchmark is for daily aggregate outputs, not electromagnetic transients.

在本机上，600 个工况的物理仿真速度为 1,095 case/s，代理模型为 92,608 case/s，实测提升 84.5 倍。该基准针对日汇总输出，不代表电磁暂态仿真。

## Figure 23. PV–battery sizing sensitivity / PV—电池容量敏感性

![Figure 23](figures/Fig23_sizing_sensitivity.png)

A deterministic sweep shows how daily grid import changes with PV and battery capacity for one fixed operating case. The plateau indicates diminishing grid-import benefit under the selected load, tariff and export assumptions.

在固定运行参数下扫描 PV 和电池容量，显示日购电量的变化；平台区表示在当前负荷、电价和上网假设下继续扩容的购电收益递减。

## Simulink status / Simulink 状态

The delivered MATLAB script can generate and run the model when a valid license is available. MATLAB/Simulink was not run in this delivery because local licensing returned 5202/5201. / 已交付可在许可证有效时生成并运行模型的 MATLAB 脚本；本次因本机许可证返回 5202/5201，未实际运行 Simulink。
