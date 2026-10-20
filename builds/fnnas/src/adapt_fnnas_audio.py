"""Adapt HongHe analog audio wiring using native FnNAS clock/pin namespaces."""
import argparse
import copy
import struct
from pathlib import Path
from adapt_honghe_dtb import Node, read_fdt, write_fdt, index, cells, string


def adapt_audio(base, stock):
    nodes, original = index(base), index(stock)
    old_handles = {struct.unpack('>I', n.props['phandle'])[0]: p
                   for p, n in original.items() if 'phandle' in n.props}
    next_handle = max(struct.unpack('>I', n.props['phandle'])[0]
                      for n in nodes.values() if 'phandle' in n.props) + 1

    def ref(path):
        nonlocal next_handle
        if path not in nodes:
            assert path.startswith('/pinctrl/'), path
            parent, name = path.rsplit('/', 1)
            ref(parent)
            n = Node(name)
            n.props = {k: v for k, v in original[path].props.items()
                       if k not in ['phandle', 'linux,phandle']}
            nodes[parent].children.append(n)
            nodes[path] = n
        node = nodes[path]
        if 'phandle' not in node.props:
            node.props['phandle'] = cells(next_handle)
            next_handle += 1
        return struct.unpack('>I', node.props['phandle'])[0]

    def pin_groups(path):
        result = []
        for handle, in struct.iter_unpack('>I', original[path].props['pinctrl-0']):
            group = old_handles[handle]
            result.append(ref(group))
            values = list(struct.unpack('>' + 'I' * (len(original[group].props['rockchip,pins']) // 4),
                                        original[group].props['rockchip,pins']))
            for i in range(3, len(values), 4):
                values[i] = ref(old_handles[values[i]])
            nodes[group].props['rockchip,pins'] = cells(*values)
        return cells(*result)

    # Keep the donor codec disabled; obtain only its target-native MCLK ID.
    donor = nodes['/i2c@fec90000/audio-codec@11']
    clock = donor.props['clocks']
    assert len(clock) == 8
    donor.props['status'] = string('disabled')
    for path in ['/headphones-audio-amplifier', '/speaker-audio-amplifier']:
        if path in nodes:
            nodes[path].props['status'] = string('disabled')

    bus = '/i2c@feab0000'
    assert not nodes[bus].children, 'Unexpected I2C3 devices; review before replacing'
    for path in [bus, '/i2s@fe470000']:
        nodes[path].props['status'] = string('okay')
        nodes[path].props['pinctrl-0'] = pin_groups(path)
        nodes[path].props['pinctrl-names'] = string('default')
    i2s = nodes['/i2s@fe470000']
    i2s.props.pop('rockchip,trcm-sync-tx-only', None)
    i2s.props.pop('i2s-lrck-gpio', None)
    # TX/RX share the TX clock, as measured in the stock board tree.
    i2s.props['rockchip,clk-trcm'] = original['/i2s@fe470000'].props['rockchip,clk-trcm']
    # Preconfigure the native TX/RX divider sources before the codec MCLK.
    # The tested clock driver rounds the source to 24.576MHz and its fraction
    # stage then supplies exactly 12.288MHz, avoiding the stale donor divider.
    assert len(i2s.props['assigned-clocks']) == 16
    i2s.props['assigned-clock-rates'] = cells(12288000, 12288000)
    codec_path = bus + '/es8316@10'
    codec = Node('es8316@10')
    codec.props = {'compatible': string('everest,es8316'), 'reg': cells(0x10),
                   '#sound-dai-cells': cells(0), 'status': string('okay'),
                   'clocks': clock, 'clock-names': string('mclk'),
                   'assigned-clocks': clock, 'assigned-clock-rates': cells(12288000),
                   'pinctrl-names': string('default'),
                   'pinctrl-0': pin_groups('/i2c@feab0000/es8316@10')}
    nodes[bus].children.append(codec)
    nodes[codec_path] = codec
    card = nodes['/sound']
    card.props = {'compatible': string('simple-audio-card'),
                  'simple-audio-card,name': string('HongHeES8336'),
                  'simple-audio-card,format': string('i2s'),
                  'simple-audio-card,mclk-fs': cells(256), 'status': string('okay'),
                  'pinctrl-names': string('default'),
                  'pinctrl-0': pin_groups('/es8316-sound'),
                  'simple-audio-card,widgets': string('Headphone') + string('Headphones') + string('Microphone') + string('Mic Jack'),
                  'simple-audio-card,routing': b''.join(string(s) for s in
                     ['Headphones', 'HPOL', 'Headphones', 'HPOR', 'MIC1', 'Mic Jack', 'Mic Jack', 'Mic Bias'])}
    gpio = struct.unpack('>III', original['/es8316-sound'].props['hp-det-gpio'])
    card.props['simple-audio-card,hp-det-gpios'] = cells(ref(old_handles[gpio[0]]), gpio[1], gpio[2])
    cpu, endpoint = Node('simple-audio-card,cpu'), Node('simple-audio-card,codec')
    cpu.props = {'sound-dai': cells(ref('/i2s@fe470000'))}
    endpoint.props = {'sound-dai': cells(ref(codec_path))}
    card.children = [cpu, endpoint]
    nodes['/sound/simple-audio-card,cpu'] = cpu
    master = cells(ref('/sound/simple-audio-card,cpu'))
    card.props['simple-audio-card,bitclock-master'] = master
    card.props['simple-audio-card,frame-master'] = master
    nodes['/chosen'].props['honghe,analog-audio'] = string('es8316-i2c3-simple-card')
    return base


def main():
    parser = argparse.ArgumentParser()
    for name in ['base', 'stock', 'out']:
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    base, reserve = read_fdt(Path(args.base).read_bytes())
    stock, _ = read_fdt(Path(args.stock).read_bytes())
    result = write_fdt(adapt_audio(base, stock), reserve)
    read_fdt(result)
    Path(args.out).write_bytes(result)
    print('HONGHE_ANALOG_AUDIO_ADAPTED', len(result))


if __name__ == '__main__':
    main()
