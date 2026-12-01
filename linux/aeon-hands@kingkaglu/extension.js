// Aeon hands: what GNOME on Wayland won't let an ordinary app do.
// Session bus: org.gnome.Shell /org/kingkaglu/AeonHands, iface org.kingkaglu.AeonHands
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const IFACE = `
<node>
  <interface name="org.kingkaglu.AeonHands">
    <method name="List"><arg type="s" direction="out" name="json"/></method>
    <method name="Activate"><arg type="u" direction="in" name="id"/><arg type="b" direction="out" name="ok"/></method>
    <method name="State"><arg type="u" direction="in" name="id"/><arg type="s" direction="in" name="state"/><arg type="b" direction="out" name="ok"/></method>
    <method name="Warp"><arg type="i" direction="in" name="x"/><arg type="i" direction="in" name="y"/><arg type="b" direction="out" name="ok"/></method>
    <method name="Pointer"><arg type="i" direction="out" name="x"/><arg type="i" direction="out" name="y"/></method>
    <method name="Overview"><arg type="b" direction="in" name="show"/><arg type="b" direction="out" name="ok"/></method>
  </interface>
</node>`;

function _windows() {
    return global.get_window_actors()
        .map(a => a.meta_window)
        .filter(w => w && !w.is_skip_taskbar() &&
                w.get_window_type() === Meta.WindowType.NORMAL);
}

function _find(id) {
    return _windows().find(w => w.get_id() === id) ?? null;
}

class Hands {
    List() {
        const focus = global.display.focus_window;
        const out = _windows().map(w => {
            const r = w.get_frame_rect();
            return {
                id: w.get_id(), title: w.get_title() ?? '', wm_class: w.get_wm_class() ?? '',
                pid: w.get_pid(), x: r.x, y: r.y, w: r.width, h: r.height,
                focused: w === focus, minimized: w.minimized,
                maximized: w.is_maximized ? w.is_maximized() : (w.get_maximized() !== 0),
                user_time: w.get_user_time(),
            };
        });
        return JSON.stringify(out);
    }

    Activate(id) {
        const w = _find(id);
        if (!w) return false;
        if (Main.overview.visible) Main.overview.hide();
        const ws = w.get_workspace();
        const t = global.get_current_time();
        if (ws) ws.activate_with_focus(w, t); else w.activate(t);
        return true;
    }

    State(id, state) {
        const w = _find(id);
        if (!w) return false;
        const t = global.get_current_time();
        switch (state) {
        case 'minimize': w.minimize(); break;
        case 'maximize':
            if (w.minimized) w.unminimize();
            if (w.set_maximize_flags) w.set_maximize_flags(Meta.MaximizeFlags.BOTH);
            else w.maximize(Meta.MaximizeFlags.BOTH);
            w.activate(t); break;
        case 'restore':
            if (w.minimized) w.unminimize();
            else if (w.set_unmaximize_flags) w.set_unmaximize_flags(Meta.MaximizeFlags.BOTH);
            else w.unmaximize(Meta.MaximizeFlags.BOTH);
            w.activate(t); break;
        case 'close': w.delete(t); break;
        default: return false;
        }
        return true;
    }

    Warp(x, y) {
        Clutter.get_default_backend().get_default_seat().warp_pointer(x, y);
        return true;
    }

    Pointer() {
        const [x, y] = global.get_pointer();
        return [x, y];
    }

    Overview(show) {
        if (show) Main.overview.show(); else Main.overview.hide();
        return true;
    }
}

export default class AeonHandsExtension extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, new Hands());
        this._dbus.export(Gio.DBus.session, '/org/kingkaglu/AeonHands');
    }

    disable() {
        this._dbus?.unexport();
        this._dbus = null;
    }
}
