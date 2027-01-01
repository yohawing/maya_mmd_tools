"""Range sampling without a Maya host."""

from unittest.mock import Mock

from mmd_tools.core import mmd_control_rig_range as rig


def test_read_combines_driven_axes_and_preserves_order():
    cmds = Mock()
    cmds.keyframe.return_value = [1.5]
    cmds.getAttr.side_effect = lambda plug, time: [(time, -time, 0)]
    plugs = ["j.rotate" + axis for axis in "ZXY"]
    samples = rig._read(cmds, plugs, (1, 2))
    assert list(samples) == plugs
    assert samples["j.rotateY"] == [(1, -1), (1.5, -1.5), (2, -2)]
    assert cmds.getAttr.call_count == 3
    assert all(call.args == ("j.rotate",) for call in cmds.getAttr.call_args_list)
