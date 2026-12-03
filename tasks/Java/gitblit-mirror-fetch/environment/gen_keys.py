#!/usr/bin/env python3
"""Generate gitblit's settings-key class from a .properties file.

Gitblit's own build (Moxie, `mx:keys`) writes com.gitblit.Keys from
src/main/distrib/data/defaults.properties before compiling. The Maven build in
this image does the same thing at generate-sources, so a key added to the
properties file is available as a Keys constant on the next `mvn` run.

Shape of the output (same as Moxie's): one nested static class per key
segment, every intermediate class carries `_ROOT` (its dotted prefix), and
each leaf is a String constant holding the full key.

usage: gen_keys.py <properties file> <fully.qualified.ClassName> <source root>
"""
import os
import re
import sys


def keys_of(path):
    keys = []
    continued = False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if continued:
                continued = line.endswith("\\")
                continue
            stripped = line.strip()
            if not stripped or stripped[0] in "#!":
                continue
            continued = stripped.endswith("\\")
            m = re.match(r"\s*([^=:\s]+)\s*[=:]?", line)
            if m and m.group(1) not in keys:
                keys.append(m.group(1))
    return keys


def build_tree(keys):
    tree = {}
    for key in keys:
        node = tree
        parts = key.split(".")
        for part in parts[:-1]:
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                child = node[part] = {}
            node = child
        node.setdefault(parts[-1], key)
    return tree


def emit(node, prefix, depth, out):
    pad = "\t" * depth
    for name in sorted(node, key=lambda n: (isinstance(node[n], dict), n)):
        value = node[name]
        ident = re.sub(r"[^A-Za-z0-9_$]", "_", name)
        if ident[:1].isdigit():
            ident = "_" + ident
        if isinstance(value, dict):
            full = prefix + name
            out.append("%spublic static final class %s {\n" % (pad, ident))
            out.append('%s\tpublic static final String _ROOT = "%s";\n' % (pad, full))
            emit(value, full + ".", depth + 1, out)
            out.append("%s}\n" % pad)
        else:
            out.append('%spublic static final String %s = "%s";\n' % (pad, ident, value))


def main():
    props, fqcn, root = sys.argv[1:4]
    pkg, _, simple = fqcn.rpartition(".")
    out = ["package %s;\n\n" % pkg,
           "/*\n * This class is auto-generated from %s.\n * Do not version control!\n */\n"
           % os.path.basename(props),
           "public final class %s {\n" % simple]
    emit(build_tree(keys_of(props)), "", 1, out)
    out.append("}\n")
    target = os.path.join(root, *pkg.split("."), simple + ".java")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    text = "".join(out)
    old = open(target, encoding="utf-8").read() if os.path.exists(target) else None
    if old != text:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)


if __name__ == "__main__":
    main()
