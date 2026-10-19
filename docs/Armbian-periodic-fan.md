# Armbian 周期通风

当前 Armbian 主机安装并启用 `honghe-fan-cycle.service`，无需重启。程序通过 pwmfan 的 hwmon PWM 接口控制，动态寻找 hwmon 编号，不解绑驱动，也不修改原内核热保护。

默认每300秒一个周期，前20秒通风：前2秒PWM255起转，其余时间PWM140。低温时其余280秒停转；达到45°C持续PWM80，55°C为140，65°C为200，75°C为255。PWM是0–255控制值，不是测得RPM；目前测速反馈未验证。温度取全部SoC热区的最高值，每秒检查，读温异常时请求全速。每次最终PWM不低于设备树原始温度表的要求。

厂商驱动也会按温度通知更新PWM，程序每秒核对并补充周期通风/额外温度下限；瞬时读数可能被内核更新。停止服务时按原设备树温度表恢复，保留内核温控。没有执行高温压力测试，不能把软件阈值检查视为热设计验收。

```bash
systemctl status honghe-fan-cycle.service
journalctl -u honghe-fan-cycle.service -n 20 --no-pager
sudo nano /etc/honghe/fan-cycle.json
sudo systemctl restart honghe-fan-cycle.service
```

配置来源 `configs/armbian/fan-cycle.json`。例如 interval_seconds=180、run_seconds=20 表示每3分钟通风20秒；kick_seconds必须小于run_seconds，run_seconds必须小于interval_seconds。修改系统配置后重启服务会立即开始一个通风周期。

取消周期策略、恢复原内核温控：

```bash
sudo systemctl disable --now honghe-fan-cycle.service
```

配置与服务已接入后续 Build-Armbian 构建，并备份至109的独立Armbian项目。已经交付的a07_apps镜像文件保持原哈希，里面没有这次新增的风扇服务；当前192.168.1.9通过在线安装生效。Ubuntu冻结资产保持原配置。
