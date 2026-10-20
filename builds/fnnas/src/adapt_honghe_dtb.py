"""Apply measured HongHe wiring to a DTB supplied with the target kernel.

Never copies clock/reset/interrupt numbers from another kernel namespace.
Only board GPIO, pinmux, PHY routing and enable settings are transferred.
"""
import argparse
import copy
import struct
from pathlib import Path

U32 = lambda n: struct.pack('>I', n)
cells = lambda *ns: b''.join(U32(n) for n in ns)
string = lambda s: s.encode() + b'\0'

class Node:
    def __init__(self, name):
        self.name, self.props, self.children = name, {}, []

def read_fdt(data):
    header = struct.unpack('>10I', data[:40])
    assert header[0] == 0xd00dfeed
    pos, strings = header[2], data[header[3]:header[3]+header[8]]
    stack, root = [], None
    while True:
        token = struct.unpack_from('>I', data, pos)[0]; pos += 4
        if token == 1:
            end = data.index(0, pos)
            n = Node(data[pos:end].decode()); pos = (end + 4) & ~3
            if stack: stack[-1].children.append(n)
            else: root = n
            stack.append(n)
        elif token == 2: stack.pop()
        elif token == 3:
            size, off = struct.unpack_from('>II', data, pos); pos += 8
            key = strings[off:strings.index(0, off)].decode()
            stack[-1].props[key] = data[pos:pos+size]; pos = (pos+size+3)&~3
        elif token == 4: pass
        elif token == 9: break
        else: raise ValueError(token)
    # Keep the original memory reserve map.
    off = header[4]; end = off
    while data[end:end+16] != bytes(16): end += 16
    return root, data[off:end+16]

def write_fdt(root, reserve):
    strs, names, chunks = bytearray(), {}, []
    def emit(n):
        chunks.append(cells(1))
        name = string(n.name); chunks.append(name + bytes((-len(name)) % 4))
        for key, val in n.props.items():
            if key not in names:
                names[key] = len(strs); strs.extend(string(key))
            chunks.append(cells(3,len(val),names[key])+val+bytes((-len(val))%4))
        for child in n.children: emit(child)
        chunks.append(cells(2))
    emit(root); chunks.append(cells(9)); structure=b''.join(chunks)
    reserve_off=40; struct_off=reserve_off+len(reserve); str_off=struct_off+len(structure)
    header=cells(0xd00dfeed,str_off+len(strs),struct_off,str_off,reserve_off,17,16,0,len(strs),len(structure))
    return header+reserve+structure+strs

def index(root):
    result={}
    def visit(n,path):
        result[path]=n
        for c in n.children: visit(c,(path.rstrip('/')+'/'+c.name))
    visit(root,'/')
    return result

def adapt(base, stock, flavor):
    target=index(base); original=index(stock)
    old_handles={struct.unpack('>I',n.props['phandle'])[0]:p for p,n in original.items() if 'phandle' in n.props}
    next_handle=max(struct.unpack('>I',n.props['phandle'])[0] for n in target.values() if 'phandle' in n.props)+1
    def ref(path):
        nonlocal next_handle
        if path not in target:
            # Missing pin group/config: clone only board pinmux nodes.
            assert path.startswith('/pinctrl/'), path
            parent,name=path.rsplit('/',1)
            ref(parent)
            n=copy.deepcopy(original[path]); n.children=[]
            n.props.pop('phandle',None); n.props.pop('linux,phandle',None)
            target[parent].children.append(n); target[path]=n
            if 'rockchip,pins' in n.props:
                v=list(struct.unpack('>'+'I'*(len(n.props['rockchip,pins'])//4),n.props['rockchip,pins']))
                for i in range(3,len(v),4): v[i]=ref(old_handles[v[i]])
                n.props['rockchip,pins']=cells(*v)
        node=target[path]
        if 'phandle' not in node.props:
            node.props['phandle']=cells(next_handle); next_handle+=1
        return struct.unpack('>I',node.props['phandle'])[0]
    def old_ref(value): return ref(old_handles[value])
    def copy_gpio(prop):
        v=struct.unpack('>III',prop)
        return cells(old_ref(v[0]),v[1],v[2])
    def copy_pins(prop):
        handles=[]
        for v in struct.iter_unpack('>I',prop):
            path=old_handles[v[0]]; handle=ref(path)
            # Same group name can describe different pins on the donor board.
            if 'rockchip,pins' in original[path].props:
                pins=list(struct.unpack('>'+'I'*(len(original[path].props['rockchip,pins'])//4),original[path].props['rockchip,pins']))
                for i in range(3,len(pins),4): pins[i]=old_ref(pins[i])
                target[path].props['rockchip,pins']=cells(*pins)
            handles.append(handle)
        return cells(*handles)
    def enable(path): target[path].props['status']=string('okay')
    if flavor=='fnnas-6.18':
        # Donor PCIe WLAN rfkill claims GPIO0_C4, which is HongHe's disk LED.
        # It is not the HongHe wireless power wiring; retain the stock LED.
        if '/rfkill' in target:
            target['/rfkill'].props['status']=string('disabled')
        # The donor ES8388/ES8328 at I2C7:0x11 is not HongHe's ES8336/ES8316.
        # Repeated codec register timeouts keep udev workers busy during boot.
        # Analog audio needs its own 6.18 binding adaptation before enabling.
        for path in ['/sound', '/i2c@fec90000/audio-codec@11']:
            if path in target: target[path].props['status']=string('disabled')
        # HongHe routes the two CPU buck regulators to I2C6, whereas the
        # Orange Pi donor routes them to I2C0. Preserve regulator phandles
        # so CPU supply references remain valid after relocating the nodes.
        donor=target['/i2c@fd880000']; board=target['/i2c@fec80000']
        for name in ['regulator@42','regulator@43']:
            regulator=next(c for c in donor.children if c.name==name)
            donor.children.remove(regulator); board.children.append(regulator)
            old_path='/i2c@fd880000/'+name
            for path in list(target):
                if path==old_path or path.startswith(old_path+'/'):
                    target[path.replace('/i2c@fd880000/','/i2c@fec80000/',1)]=target.pop(path)
        for child in board.children:
            if child.name in ['rtc@51','usb-typec@22']:
                child.props['status']=string('disabled')
        donor.props['status']=string('disabled')
        enable('/i2c@fec80000')
        board.props['pinctrl-0']=copy_pins(original['/i2c@fec80000'].props['pinctrl-0'])
        board.props['pinctrl-names']=string('default')
        # Donor UART9 uses GPIO2_C2, part of HongHe's GMAC0 receive bus.
        target['/serial@febc0000'].props['status']=string('disabled')
        # Factory disables SFC and I2S2. Donor pinmux for these controllers
        # occupies GPIO2_B/C and GPIO4_C pins used by HongHe's GMAC0.
        for path in ['/spi@fe2b0000','/i2s@fe490000']:
            assert original[path].props['status']==string('disabled'),path
            target[path].props['status']=string('disabled')
        # The donor Type-C SBU GPIOs and role graph do not describe HongHe's
        # fixed USB hub and separate USB2 peripheral connector. Retain native
        # one-cell PHY arguments, clocks, resets and GRFs for the 6.18 driver.
        phy0 = target['/phy@fed80000']
        for key in ['mode-switch', 'orientation-switch', 'svid',
                    'sbu1-dc-gpios', 'sbu2-dc-gpios', 'rockchip,dp-lane-mux']:
            phy0.props.pop(key, None)
        graph_roots = ['/phy@fed80000/port', '/usb@fc000000/port']
        graph_handles = {struct.unpack('>I', n.props['phandle'])[0]
                         for path, n in target.items()
                         if any(path == p or path.startswith(p + '/') for p in graph_roots)
                         and 'phandle' in n.props}
        for path, node in target.items():
            remote = node.props.get('remote-endpoint')
            if remote and (struct.unpack('>I', remote)[0] in graph_handles or
                           any(path == p or path.startswith(p + '/') for p in graph_roots)):
                node.props.pop('remote-endpoint')
        host = target['/usb@fc000000']
        host.props.pop('usb-role-switch', None)
        host.props.pop('extcon', None)
        host.props['dr_mode'] = string('host')
        host.props['maximum-speed'] = string('super-speed')
        enable('/phy@fed80000'); enable('/usb@fc000000')
        target['/phy@fed90000'].props['status'] = string('disabled')
        gadget = target['/usb@fc400000']
        assert len(gadget.props['phys']) == 12
        gadget.props['phys'] = gadget.props['phys'][:4]
        gadget.props['phy-names'] = string('usb2-phy')
        gadget.props['dr_mode'] = string('peripheral')
        gadget.props['maximum-speed'] = string('high-speed')
        enable('/usb@fc400000')
        # The front RTS5411 hub's SuperSpeed companion uses USBHOST3_0,
        # separate from the two DRD controllers and its USB2 EHCI companion.
        assert original['/usbhost3_0/usb@fcd00000'].props['status'] == string('okay')
        enable('/phy@fee20000'); enable('/usb@fcd00000')
        for path in ['/dp@fde50000', '/dp@fde60000']:
            if path in target:
                target[path].props['status'] = string('disabled')
    base.props['model']=string('HiteVision HongHe E088 RK3588 ('+flavor+')')
    base.props['compatible']=string('honghe,e088')+string('rockchip,rk3588')
    # Remove board-specific GPIO controls from the donor board. They are restored
    # below using the measured HongHe pins rather than donor-board pins.
    for p,n in list(target.items()):
        if p.count('/')==1 and n.props.get('compatible')==string('regulator-fixed'):
            for key in ['gpio','gpios','pinctrl-0','pinctrl-names']:
                n.props.pop(key,None)
        if n.props.get('compatible') in [string('gpio-leds'),string('gpio-keys'),string('adc-keys')]:
            n.props['status']=string('disabled')
    for path in ['/pcie@fe170000','/pcie@fe180000','/ethernet@fe1c0000']:
        if path in target: target[path].props['status']=string('disabled')
    # The factory tree enables both PCIe3 ports as well as PCIe2x1L2.
    # Keep all three: the physical NIC mapping must be verified on hardware.
    for path in ['/pcie@fe150000','/pcie@fe160000','/pcie@fe190000']:
        enable(path)
        target[path].props['reset-gpios']=copy_gpio(original[path].props['reset-gpios'])
        target[path].props.pop('pinctrl-0',None)
        target[path].props.pop('pinctrl-names',None)
    phy=target['/phy@fee80000']; enable('/phy@fee80000')
    if flavor=='ubuntu-6.1.99': phy.props['rockchip,pcie30-phymode']=cells(0)
    else: phy.props['data-lanes']=cells(1,1,2,2)
    # Reference clock generator and PCIe power enable GPIOs found in stock DTS.
    controls=['/pcie_pwd_h','/PI6C557_pwd_h','/hub-rst-h','/usb30-pwd-h','/pi3-h','/otg-pwr-con','/otg-switch-con','/hdmi-pwd-h']
    for path in controls:
        if path in original:
            src=original[path]; n=target.get(path)
            if n is None:
                n=Node(path[1:]); base.children.append(n); target[path]=n
            n.props={k:v for k,v in src.props.items() if k not in ['phandle','vin-supply','gpio','gpios','pinctrl-0','pinctrl-names']}
            n.props['gpio']=copy_gpio(src.props['gpio'])
    n=Node('honghe-fan-power'); n.props={'compatible':string('regulator-fixed'),'regulator-name':string('honghe_fan_power'),'regulator-always-on':b'','regulator-boot-on':b'','enable-active-high':b'','gpio':copy_gpio(original['/jw_io_control'].props['fan_power'])}
    base.children.append(n)
    # Configure HongHe disk activity LED using GPIO0_C4 (red_led_h)
    leds=Node('leds'); leds.props={'compatible':string('gpio-leds')}
    disk_led=Node('disk'); disk_led.props={'label':string('honghe:red:disk'),'gpios':copy_gpio(original['/red_led_h'].props['gpio']),'linux,default-trigger':string('disk-activity'),'default-state':string('on')}
    leds.children.append(disk_led); base.children.append(leds); target['/leds']=leds; target['/leds/disk']=disk_led
    # Restore GMAC0 wiring (separate from both front POE/PCIe NICs).
    path='/ethernet@fe1b0000'; n=target[path]; src=original[path]; enable(path)
    for key in ['phy-mode','clock_in_out','tx_delay','snps,reset-active-low','snps,reset-delays-us','local-mac-address']:
        if key in src.props: n.props[key]=src.props[key]
    n.props['rx_delay']=cells(0)
    n.props['snps,reset-gpio']=copy_gpio(src.props['snps,reset-gpio'])
    n.props['snps,reset-gpios']=n.props['snps,reset-gpio']
    n.props['pinctrl-names']=string('default')
    n.props['pinctrl-0']=copy_pins(src.props['pinctrl-0'])
    # The native donor PHY node is kept to preserve target-kernel bindings.
    mdio=next(c for c in n.children if c.name=='mdio')
    phyn=next((c for c in mdio.children if c.name.endswith('@1')),None)
    if phyn is None:
        phyn=Node('ethernet-phy@1')
        phyn.props={'compatible':string('ethernet-phy-ieee802.3-c22'),'reg':cells(1)}
        mdio.children.append(phyn)
        target[path+'/mdio/'+phyn.name]=phyn
    n.props['phy-handle']=cells(ref(path+'/mdio/'+phyn.name))
    phyn.props.pop('reset-gpios',None)
    phyn.props.pop('pinctrl-0',None)
    phyn.props.pop('pinctrl-names',None)
    # Restore SATA on combphy1; disable the donor PCIe2 controller sharing it.
    for path in ['/sata@fe220000','/phy@fee10000','/phy@fee00000']: enable(path)
    # HongHe's stock board uses USB/DP PHY0 without the donor Type-C mux.
    # PHY1 is disabled; its DWC3 port uses only USB2 in peripheral mode.
    # Keep native clock/reset/GRF bindings, and transfer board topology only.
    if flavor=='ubuntu-6.1.99':
        # Restore factory analog codec wiring. The factory firmware uses the
        # ES8316 compatible at I2C3/0x10; do not assume the seller's chip label.
        # Factory SDMMC is disabled: GPIO4_D4/D5 are LT6911 detect/power.
        for path in ['/mmc@fe2c0000','/es8388-sound','/i2c@fec90000','/i2c@fec90000/es8388@11','/serial@febc0000','/spi@fe2b0000']:
            if path in target: target[path].props['status']=string('disabled')
        for path in ['/i2c@feab0000','/i2s@fe470000','/serial@feba0000','/hdmirx-controller@fdee0000','/i2s@fddf8000']:
            enable(path)
            if 'pinctrl-0' in original[path].props:
                target[path].props['pinctrl-0']=copy_pins(original[path].props['pinctrl-0'])
                target[path].props['pinctrl-names']=string('default')
                target[path].props.pop('pinctrl-1',None); target[path].props.pop('pinctrl-2',None)
        i2s=target['/i2s@fe470000']
        for key in ['i2s-lrck-gpio','rockchip,trcm-sync-tx-only']: i2s.props.pop(key,None)
        i2s.props['rockchip,clk-trcm']=original['/i2s@fe470000'].props['rockchip,clk-trcm']
        codec_path='/i2c@feab0000/es8316@10'
        # Donor camera sensors share this bus/address and have endpoints to
        # the replaced CSI graph. They are not fitted on the HongHe board.
        target['/i2c@feab0000'].children=[]
        codec=Node('es8316@10');target['/i2c@feab0000'].children.append(codec);target[codec_path]=codec
        src=original[codec_path]
        codec.props={k:v for k,v in src.props.items() if k not in ['phandle','clocks','assigned-clocks','pinctrl-0']}
        # Reuse the native kernel's clock-output provider and its parent clock.
        mclk_path='/clocks/mclkout-i2s0@fd58c318'
        codec.props['clocks']=cells(ref(mclk_path))
        codec.props['assigned-clocks']=target[mclk_path].props['clocks']
        codec.props['pinctrl-0']=copy_pins(src.props['pinctrl-0'])
        path='/es8316-sound'; card=copy.deepcopy(original[path]);base.children.append(card);target[path]=card
        card.props.pop('phandle',None)
        for key in ['rockchip,cpu','rockchip,codec']:
            card.props[key]=cells(old_ref(struct.unpack('>I',card.props[key])[0]))
        card.props['hp-det-gpio']=copy_gpio(card.props['hp-det-gpio'])
        io=struct.unpack('>II',card.props['io-channels']);card.props['io-channels']=cells(old_ref(io[0]),io[1])
        card.props['pinctrl-0']=copy_pins(card.props['pinctrl-0'])
        rx=target['/hdmirx-controller@fdee0000'];src=original['/hdmirx-controller@fdee0000']
        for key in ['hdmirx-det-gpios','hdmirx-hpdin-gpios']:
            if key in src.props: rx.props[key]=copy_gpio(src.props[key])
        rx.props['hpd-trigger-level']=src.props['hpd-trigger-level']
        if '/hdmiin-sound' in target: enable('/hdmiin-sound')
        # The factory also has an LT6911UXC HDMI-to-MIPI input. Restore its
        # board graph while retaining native CIF/CSI clock/reset namespaces.
        for path in ['/i2c@feac0000','/csi2-dphy0','/csi2-dphy0-hw@fedc0000','/mipi2-csi2','/rkcif-mipi-lvds2','/rkcif@fdce0000','/iommu@fdce0800','/i2s@fe4a0000']:
            enable(path)
            if 'pinctrl-0' in original[path].props:
                target[path].props['pinctrl-0']=copy_pins(original[path].props['pinctrl-0'])
                target[path].props['pinctrl-names']=string('default')
                target[path].props.pop('pinctrl-1',None);target[path].props.pop('pinctrl-2',None)
        target['/i2s@fe4a0000'].props.pop('rockchip,trcm-sync-tx-only',None)
        if 'rockchip,clk-trcm' in original['/i2s@fe4a0000'].props:
            target['/i2s@fe4a0000'].props['rockchip,clk-trcm']=original['/i2s@fe4a0000'].props['rockchip,clk-trcm']
        cloned=[]
        def register_clone(node,path):
            node.props.pop('phandle',None);node.props.pop('linux,phandle',None)
            target[path]=node;cloned.append((path,node))
            for child in node.children: register_clone(child,path+'/'+child.name)
        for path in ['/external-camera-clock','/lt_6911-hdmiin-dc','/lt7911-hdmiin-sound','/i2c@feac0000/lt6911uxc@2b']:
            parent=base if path.count('/')==1 else target[path.rsplit('/',1)[0]]
            node=copy.deepcopy(original[path]);parent.children.append(node);register_clone(node,path)
        for path in ['/csi2-dphy0','/mipi2-csi2','/rkcif-mipi-lvds2']:
            # Donor sensor endpoints must not remain in the active graph.
            target[path].children=copy.deepcopy(original[path].children)
            for child in target[path].children: register_clone(child,path+'/'+child.name)
        for path,node in cloned:
            for key,value in list(node.props.items()):
                if key in ['remote-endpoint','sound-dai','clocks','interrupt-parent','simple-audio-card,bitclock-master','simple-audio-card,frame-master']:
                    node.props[key]=cells(*(old_ref(x[0]) for x in struct.iter_unpack('>I',value)))
                elif key.endswith('-gpios'): node.props[key]=copy_gpio(value)
        # Measured: GPIO3_B1 high releases reset and permits chip ID 0x0417.
        # This vendor driver leaves logical reset=0, requiring ACTIVE_LOW.
        lt=target['/i2c@feac0000/lt6911uxc@2b']
        reset=list(struct.unpack('>III',lt.props['reset-gpios']))
        reset[2]=1
        lt.props['reset-gpios']=cells(*reset)
        path='/phy@fed80000'; n=target[path]; src=original[path]
        for key in ['orientation-switch','svid','sbu1-dc-gpios','sbu2-dc-gpios']:
            n.props.pop(key,None)
        n.children=[c for c in n.children if c.name!='port']
        n.props['rockchip,dp-lane-mux']=src.props['rockchip,dp-lane-mux']
        for path in ['/phy@fed80000/dp-port','/phy@fed90000','/phy@fed90000/dp-port','/phy@fed90000/u3-port','/dp@fde50000','/dp@fde60000','/i2c@fec80000/fusb302@22']:
            if path in target: target[path].props['status']=string('disabled')
        if '/i2c@fec80000/fusb302@22' in target:
            target['/i2c@fec80000/fusb302@22'].children=[]
        path='/usbdrd3_0/usb@fc000000'; n=target[path]
        n.props.pop('usb-role-switch',None)
        n.children=[c for c in n.children if c.name not in ['port','ports']]
        n.props['extcon']=cells(old_ref(struct.unpack('>I',original[path].props['extcon'])[0]))
        path='/usbdrd3_1/usb@fc400000'; n=target[path]
        # Both native and stock usb2/usb3 PHY providers have zero argument cells.
        n.props['phys']=n.props['phys'][:4]
        n.props['phy-names']=string('usb2-phy')
        for key in ['dr_mode','maximum-speed']: n.props[key]=original[path].props[key]
    # Native fan controller and pin mux are redirected to the stock PWM.
    fan=target.get('/pwm-fan')
    if fan:
        old_pwm=struct.unpack('>IIII',original['/pwm-fan'].props['pwms'])
        pwm_path=old_handles[old_pwm[0]]; enable(pwm_path)
        fan.props['pwms']=cells(ref(pwm_path),*old_pwm[1:])
        src_pwm=original[pwm_path]
        if 'pinctrl-0' in src_pwm.props:
            target[pwm_path].props['pinctrl-0']=copy_pins(src_pwm.props['pinctrl-0'])
            # Vendor 6.1 PWM explicitly looks up "active"; mainline uses
            # the standard "default" state. These bindings are not interchangeable.
            target[pwm_path].props['pinctrl-names']=string('active' if flavor=='ubuntu-6.1.99' else 'default')
        fan.props['status']=string('okay')
        fan.props.pop('interrupts',None); fan.props.pop('interrupt-parent',None)
        if 'interrupts' in original['/pwm-fan'].props:
            fan.props['interrupts']=original['/pwm-fan'].props['interrupts']
            fan.props['interrupt-parent']=cells(old_ref(struct.unpack('>I',original['/pwm-fan'].props['interrupt-parent'])[0]))
        if flavor=='ubuntu-6.1.99':
            fan.props['cooling-levels']=original['/pwm-fan'].props['cooling-levels']
            # Factory state 6 at 85C exceeds its six cooling levels. State 5
            # already requests full speed at 80C; retain only valid states.
            fan.props['rockchip,temp-trips']=original['/pwm-fan'].props['rockchip,temp-trips'][:40]
        else:
            # Keep the mainline thermal map's five states, but permit the
            # HongHe fan to reach full duty in its highest cooling state.
            fan.props['cooling-levels']=cells(0,80,140,200,255)
    # Remove stale Android and bootloader runtime addresses; boot scripts supply them.
    enable('/serial@feb50000')
    # Stock UART2 is routed through the FIQ console's M0 pins. The donor's
    # disabled UART2 M1 pins include GPIO4_D0, used by HongHe USB power.
    target['/serial@feb50000'].props['pinctrl-0']=copy_pins(original['/fiq-debugger'].props['pinctrl-0'])
    target['/serial@feb50000'].props['pinctrl-names']=string('default')
    if '/fiq-debugger' in target:
        target['/fiq-debugger'].props['status']=string('disabled')
    chosen=target.get('/chosen')
    if chosen is None:
        chosen=Node('chosen');base.children.append(chosen);target['/chosen']=chosen
    for key in ['bootargs','linux,initrd-start','linux,initrd-end']: chosen.props.pop(key,None)
    chosen.props['stdout-path']=string('serial2:1500000n8')
    if flavor == 'fnnas-6.18':
        chosen.props['honghe,usb-topology'] = string('fixed-host-usb2-gadget')
    return base

def main():
    p=argparse.ArgumentParser(); p.add_argument('--base',required=True);p.add_argument('--stock',required=True);p.add_argument('--out',required=True);p.add_argument('--flavor',choices=['ubuntu-6.1.99','fnnas-6.18'],required=True)
    a=p.parse_args(); base,reserve=read_fdt(Path(a.base).read_bytes());stock,_=read_fdt(Path(a.stock).read_bytes())
    result=write_fdt(adapt(base,stock,a.flavor),reserve)
    # Validate our emitted tree is structurally readable before delivery.
    tree,_=read_fdt(result); nodes=index(tree)
    handles={struct.unpack('>I',n.props['phandle'])[0]:n for n in nodes.values() if 'phandle' in n.props}
    for path,node in nodes.items():
        if 'remote-endpoint' in node.props:
            endpoint=struct.unpack('>I',node.props['remote-endpoint'])[0]
            assert endpoint in handles,('Missing endpoint',path,endpoint)
            assert handles[endpoint].props.get('remote-endpoint')==node.props.get('phandle'),('Nonreciprocal endpoint',path)
    for path in ['/pcie@fe150000','/pcie@fe160000','/pcie@fe190000','/sata@fe220000']:
        assert nodes[path].props['status']==string('okay'),path
    if a.flavor=='fnnas-6.18':
        # Detect donor pin users that would prevent GMAC0 from binding.
        def active(path):
            parts=path.split('/')
            return all(nodes['/'.join(parts[:i]) or '/'].props.get('status',string('okay'))
                       not in [string('disabled'),string('reserved')]
                       for i in range(1,len(parts)+1))
        def pins(node):
            result=set()
            for handle, in struct.iter_unpack('>I',node.props.get('pinctrl-0',b'')):
                group=handles[handle]
                for bank,pin,_,_ in struct.iter_unpack('>IIII',group.props.get('rockchip,pins',b'')):
                    result.add((bank,pin))
            return result
        gmac='/ethernet@fe1b0000'; required=pins(nodes[gmac])
        for path,node in nodes.items():
            if path!=gmac and 'compatible' in node.props and active(path):
                overlap=required & pins(node)
                assert not overlap,('GMAC0 pin conflict',path,sorted(overlap))
    Path(a.out).write_bytes(result)
    print(a.out,len(result),'bytes')

if __name__=='__main__': main()
