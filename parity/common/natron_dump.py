"""Loaded by NatronRenderer -l: dump each node's effective parameter values to JSON."""
import json
import os
import NatronEngine


def param_value(p):
    out = []
    if isinstance(p, NatronEngine.ParametricParam):
        for d in range(p.getNumDimensions()):
            out.append({'curve': [[x / 100.0, p.getValue(d, x / 100.0)] for x in range(-50, 151)]})
        return out
    n = p.getNumDimensions() if hasattr(p, 'getNumDimensions') else 1
    for d in range(n):
        e = {}
        try:
            v = p.getValue(d) if n > 1 else p.getValue()
        except Exception:
            try:
                v = p.getValue()
            except Exception:
                continue
        if isinstance(p, NatronEngine.ChoiceParam):
            try:
                e['option'] = p.getOption(v)
            except Exception:
                pass
        e['v'] = v if isinstance(v, (int, float, str, bool)) else str(v)
        try:
            if p.getIsAnimated(d):
                e['animated'] = True
                nk = p.getNumKeys(d)
                kt = []
                for i in range(nk):
                    r = p.getKeyTime(i, d)
                    kt.append(r[1] if isinstance(r, (tuple, list)) else r)
                e['keytimes'] = kt
                samp = {}
                for t in kt:
                    for dt in (-1e-3, 0.0, 1e-3):
                        samp['%.4f' % (t + dt)] = p.getValueAtTime(t + dt, d)
                for i in range(0, 401):
                    t = i * 0.25
                    samp['%.4f' % t] = p.getValueAtTime(t, d)
                e['samples'] = samp
        except Exception as ex:
            e['anim_err'] = repr(ex)
        try:
            ex = p.getExpression(d)
            if ex and ex[0]:
                e['expr'] = ex[0]
        except Exception:
            pass
        out.append(e)
    return out


def dump_node(n):
    d = {'plugin': n.getPluginID(), 'inputs': {}, 'params': {}}
    try:
        d['version'] = [n.getPluginVersion()[0], n.getPluginVersion()[1]]
    except Exception:
        pass
    for i in range(n.getMaxInputCount()):
        src = n.getInput(i)
        d['inputs'][str(i) + ':' + n.getInputLabel(i)] = src.getScriptName() if src else None
    for p in n.getParams():
        try:
            d['params'][p.getScriptName()] = param_value(p)
        except Exception as e:
            d['params'][p.getScriptName()] = repr(e)
    try:
        sub = n.getChildren()
        if sub:
            d['children'] = {c.getScriptName(): dump_node(c) for c in sub}
    except Exception:
        pass
    return d


out = {n.getScriptName(): dump_node(n) for n in app.getChildren()}
json.dump(out, open(os.environ['NATRON_DUMP_JSON'], 'w'), indent=1, default=str)
print('DUMP DONE', len(out))
# the project's own writers render into the dump's directory, not into the project
for n in app.getChildren():
    if n.getPluginID() in ('fr.inria.built-in.Write', 'fr.inria.openfx.WriteOIIO'):
        n.getParam('filename').setValue(os.environ['NATRON_DUMP_JSON'] + '.' + n.getScriptName()
                                        + '.#.png')
