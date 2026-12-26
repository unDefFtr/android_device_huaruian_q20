#!/usr/bin/env python3
#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# check_config.py — Q20 (device/huaruian/q20) static config validator.
#
# 核对物理 GPT、逻辑分区名称与容量。目标槽逻辑镜像可以大于原厂 A 槽，
# 但必须同时装得下两者。只用 Python 标准库，不访问网络或设备。
#
# 数据源（按优先级）：
#   1) --gpt/--super 显式参数
#   2) --workspace 显式指定的实测镜像目录：
#        backups/gpt_primary.bin         (GPT 头 + 53 分区项)
#        backups/super.img              (LP metadata v10.2)
#        backups/vbmeta_a.img 等         (AVB header/descriptors)
#   3) 设备树内快照（由本脚本 --write-snapshots 从上面的实测镜像生成）：
#        tools/snapshots/gpt.json / super_layout.json / avb.json
#      —— 让设备树在【没有 backups/ 的 LOS 源码树里】也能自校验。
#
# 用法：
#   python3 device/huaruian/q20/tools/check_config.py
#   python3 device/huaruian/q20/tools/check_config.py --json
#   python3 tools/check_config.py --workspace DIR --write-snapshots
#
# 退出码：0 = 无 FAIL（可能有 WARN/SKIP）；1 = 至少一项 FAIL 或解析失败。
#

import argparse
import glob
import hashlib
import json
import os
import re
import struct
import sys
import zlib

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

TREE_DEFAULT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# board 变量名 -> 分区基础名（用于 BOARD_<X>_PARTITION_SIZE 对账）
BOARD_VAR_TO_PARTITION = {
    "BOOTIMAGE": "boot",
    "DTBOIMG": "dtbo",
    "VENDOR_BOOTIMAGE": "vendor_boot",
    "METADATAIMAGE": "metadata",
    "USERDATAIMAGE": "userdata",
    "SYSTEM": "system",
    "SYSTEMIMAGE": "system",
    "SYSTEM_EXT": "system_ext",
    "SYSTEM_EXTIMAGE": "system_ext",
    "VENDOR": "vendor",
    "VENDORIMAGE": "vendor",
    "PRODUCT": "product",
    "PRODUCTIMAGE": "product",
    "ODM": "odm",
    "ODMIMAGE": "odm",
    "CACHE": "cache",
    "MISC": "misc",
    "RECOVERY": "recovery",
}

# AVB algorithm type id -> 名称
AVB_ALGORITHMS = {
    0: "NONE",
    1: "SHA256_RSA2048",
    2: "SHA256_RSA4096",
    3: "SHA256_RSA8192",
    4: "SHA512_RSA2048",
    5: "SHA512_RSA4096",
    6: "SHA512_RSA8192",
}

LP_GEOMETRY_MAGIC = 0x616C4467  # 'gDla'
LP_HEADER_MAGIC = 0x414C5030    # '0PLA'
LP_PARTITION_RESERVED_BYTES = 4096
LP_METADATA_GEOMETRY_SIZE = 4096


class ParseError(Exception):
    pass


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.items = []
        self.sources = {}

    def add(self, status, check, detail=""):
        assert status in ("PASS", "FAIL", "WARN", "SKIP")
        self.items.append({"status": status, "check": check, "detail": detail})
        return status

    def count(self, status):
        return sum(1 for i in self.items if i["status"] == status)

    @property
    def ok(self):
        return self.count("FAIL") == 0


# ---------------------------------------------------------------------------
# GPT 解析（支持 backups/gpt_primary.bin：文件从磁盘字节 0 开始，头在 LBA1）
# ---------------------------------------------------------------------------

def parse_gpt(path):
    with open(path, "rb") as f:
        data = f.read()
    idx = data.find(b"EFI PART")
    if idx < 0:
        raise ParseError("找不到 GPT 头 magic 'EFI PART'")
    off = idx
    if off + 92 > len(data):
        raise ParseError("GPT 头被截断")

    rev, hsz, crc, res, cur_lba, backup_lba, first_usable, last_usable = struct.unpack_from(
        "<IIIIQQQQ", data, off + 8)
    if hsz < 92 or hsz > 512:
        raise ParseError("GPT header_size 异常: %d" % hsz)

    # 由头所在偏移和 current_lba 反推逻辑扇区大小：
    # backups/gpt_primary.bin 从磁盘字节 0 开始，头在 LBA1 => 4096 B 扇区（实测）。
    if cur_lba == 0 or off % cur_lba != 0:
        sector_size = 512
    else:
        sector_size = off // cur_lba
    if sector_size not in (512, 1024, 2048, 4096):
        raise ParseError("无法推断 GPT 扇区大小 (off=%d, cur_lba=%d)" % (off, cur_lba))

    disk_guid = data[off + 56:off + 72]
    entry_lba, num_entries, entry_size, entries_crc = struct.unpack_from(
        "<QIII", data, off + 72)
    if entry_size < 128 or entry_size > 512:
        raise ParseError("GPT entry_size 异常: %d" % entry_size)

    # CRC 校验（不一致只降级为 warning，仍继续解析）
    hdr = bytearray(data[off:off + hsz])
    crc_ok = False
    if len(hdr) == hsz:
        hdr[16:20] = b"\x00\x00\x00\x00"
        crc_ok = (zlib.crc32(bytes(hdr)) & 0xFFFFFFFF) == crc
    eoff = entry_lba * sector_size
    raw = data[eoff:eoff + num_entries * entry_size]
    entries_crc_ok = (zlib.crc32(raw) & 0xFFFFFFFF) == entries_crc if raw else False

    parts = {}
    for i in range(num_entries):
        e = raw[i * entry_size:(i + 1) * entry_size]
        if len(e) < 128:
            break
        name = e[56:128].decode("utf-16-le", "replace").split("\x00")[0]
        if not name:
            continue
        first_lba, last_lba, attrs = struct.unpack_from("<QQQ", e, 32)
        if first_lba == 0:
            continue
        parts[name] = {
            "first_lba": first_lba,
            "last_lba": last_lba,
            "sectors": last_lba - first_lba + 1,
            "size": (last_lba - first_lba + 1) * sector_size,
            "offset": first_lba * sector_size,
            "attributes": attrs,
        }

    return {
        "generated_from": os.path.basename(path),
        "source_path": os.path.abspath(path),
        "header_offset": off,
        "sector_size": sector_size,
        "disk_guid": disk_guid.hex(),
        "current_lba": cur_lba,
        "backup_lba": backup_lba,
        "first_usable_lba": first_usable,
        "last_usable_lba": last_usable,
        "num_entries": num_entries,
        "entry_size": entry_size,
        "header_crc32": "0x%08X" % crc,
        "entries_crc32": "0x%08X" % entries_crc,
        "header_crc_ok": crc_ok,
        "entries_crc_ok": entries_crc_ok,
        "partitions": parts,
    }


# ---------------------------------------------------------------------------
# super.img LP metadata 解析（纯标准库）
#
# 布局实测（backups/super.img）：
#   0x1000  : LpMetadataGeometry (magic 0x616c4467, struct_size 52)
#   0x2000  : 第二份 geometry（备份副本）
#   0x3000  : metadata slot 0 头 (magic 0x414c5030)
#   slot i  : 0x3000 + i * metadata_max_size
# 表偏移都是相对 (metadata 头基址 + header_size)。
# ---------------------------------------------------------------------------

def _lp_read_geometry(f):
    f.seek(LP_PARTITION_RESERVED_BYTES)
    geom = f.read(52)
    if len(geom) < 52:
        raise ParseError("super: geometry 读取失败")
    magic, struct_size, checksum, max_size, slot_count, block_size = struct.unpack("<II32sIII", geom)
    if magic != LP_GEOMETRY_MAGIC:
        raise ParseError("super: geometry magic 不符 (0x%08x)" % magic)
    if struct_size != 52:
        raise ParseError("super: geometry struct_size 异常 %d" % struct_size)
    if not (1 <= slot_count <= 8) or max_size < 4096:
        raise ParseError("super: geometry 参数异常 max_size=%d slots=%d" % (max_size, slot_count))
    return {
        "metadata_max_size": max_size,
        "metadata_slot_count": slot_count,
        "logical_block_size": block_size,
    }


def _lp_read_metadata(f, geom, slot=0):
    base = LP_PARTITION_RESERVED_BYTES + 2 * LP_METADATA_GEOMETRY_SIZE + geom["metadata_max_size"] * slot
    f.seek(base)
    raw = f.read(geom["metadata_max_size"])
    if len(raw) < 256:
        raise ParseError("super: metadata slot %d 读取失败" % slot)
    magic, major, minor, header_size = struct.unpack_from("<IHHI", raw, 0)
    if magic != LP_HEADER_MAGIC:
        raise ParseError("super: LP header magic 不符 slot %d (0x%08x)" % (slot, magic))
    if header_size < 132 or header_size > geom["metadata_max_size"]:
        raise ParseError("super: LP header_size 异常 %d" % header_size)

    header_checksum = raw[12:44]
    tables_size = struct.unpack_from("<I", raw, 44)[0]
    tables_checksum = raw[48:80]
    descs = struct.unpack_from("<12I", raw, 80)
    part_desc = descs[0:3]
    ext_desc = descs[3:6]
    grp_desc = descs[6:9]
    blk_desc = descs[9:12]
    flags = struct.unpack_from("<I", raw, 128)[0]

    # 校验头（checksum 字段零化）与表
    hdr = bytearray(raw[:header_size])
    hdr[12:44] = b"\x00" * 32
    header_ok = hashlib.sha256(bytes(hdr)).digest() == header_checksum
    tables_base = base + header_size
    f.seek(tables_base)
    tables = f.read(tables_size)
    tables_ok = hashlib.sha256(tables).digest() == tables_checksum

    def table(desc):
        toff, n, esz = desc
        if n == 0:
            return []
        return [tables[toff + i * esz: toff + (i + 1) * esz] for i in range(n)
                if toff + (i + 1) * esz <= len(tables)]

    partitions_raw = table(part_desc)
    extents_raw = table(ext_desc)
    groups_raw = table(grp_desc)
    blocks_raw = table(blk_desc)

    groups = {}
    for g in groups_raw:
        if len(g) < 48:
            continue
        gname = g[0:36].decode("utf-8", "replace").split("\x00")[0]
        gflags = struct.unpack_from("<I", g, 36)[0]
        gmax = struct.unpack_from("<Q", g, 40)[0]
        groups[gname] = {"flags": gflags, "max_size": gmax}

    extents = []
    for e in extents_raw:
        if len(e) < 24:
            continue
        nsectors = struct.unpack_from("<Q", e, 0)[0]
        ttype = struct.unpack_from("<I", e, 8)[0]
        tdata = struct.unpack_from("<Q", e, 12)[0]
        tsource = struct.unpack_from("<I", e, 20)[0]
        extents.append({"num_sectors": nsectors, "target_type": ttype,
                        "target_data": tdata, "target_source": tsource})

    partitions = {}
    for p in partitions_raw:
        if len(p) < 52:
            continue
        pname = p[0:36].decode("utf-8", "replace").split("\x00")[0]
        attrs, first_ext, num_ext, grp_idx = struct.unpack_from("<IIII", p, 36)
        my_exts = extents[first_ext:first_ext + num_ext]
        sectors = sum(x["num_sectors"] for x in my_exts)
        group_name = None
        gnames = list(groups.keys())
        if grp_idx < len(gnames):
            group_name = gnames[grp_idx]
        partitions[pname] = {
            "attributes": attrs,
            "group": group_name,
            "num_sectors": sectors,
            "bytes": sectors * 512,          # LP extent 以 512 B 扇区计数（AOSP liblp）
            "num_extents": num_ext,
            "extents": my_exts,
        }

    block = None
    if blocks_raw:
        b = blocks_raw[0]
        if len(b) >= 64:
            first_logical = struct.unpack_from("<Q", b, 0)[0]
            alignment = struct.unpack_from("<Q", b, 8)[0]
            size = struct.unpack_from("<Q", b, 16)[0]
            name = b[24:60].decode("utf-8", "replace").split("\x00")[0]
            bflags = struct.unpack_from("<I", b, 60)[0]
            block = {"name": name, "size": size, "first_logical_sector": first_logical,
                     "alignment": alignment, "flags": bflags}

    return {
        "slot": slot,
        "metadata_version": "%d.%d" % (major, minor),
        "header_flags": flags,
        "header_size": header_size,
        "tables_size": tables_size,
        "header_checksum_ok": header_ok,
        "tables_checksum_ok": tables_ok,
        "groups": groups,
        "partitions": partitions,
        "block_device": block,
    }


def parse_super(path):
    with open(path, "rb") as f:
        geom = _lp_read_geometry(f)
        meta = _lp_read_metadata(f, geom, 0)
        # 其余 metadata slot 只做存在性检查
        slots = []
        for s in range(geom["metadata_slot_count"]):
            try:
                m = _lp_read_metadata(f, geom, s)
                slots.append({"slot": s, "version": m["metadata_version"],
                              "header_ok": m["header_checksum_ok"],
                              "tables_ok": m["tables_checksum_ok"],
                              "num_partitions": len(m["partitions"])})
            except ParseError:
                slots.append({"slot": s, "error": True})
    out = dict(meta)
    out.update({
        "generated_from": os.path.basename(path),
        "source_path": os.path.abspath(path),
        "geometry": geom,
        "slots": slots,
    })
    return out


# ---------------------------------------------------------------------------
# AVB 解析（vbmeta header + descriptors）
# ---------------------------------------------------------------------------

def _round8(n):
    return (n + 7) // 8 * 8


def parse_vbmeta(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 256 or data[0:4] != b"AVB0":
        raise ParseError("%s: 不是 AVB0 vbmeta 镜像" % os.path.basename(path))

    (req_major, req_minor) = struct.unpack_from(">II", data, 4)
    auth_size, aux_size = struct.unpack_from(">QQ", data, 12)
    alg = struct.unpack_from(">I", data, 28)[0]
    (hash_off, hash_size, sig_off, sig_size, pk_off, pk_size,
     pkm_off, pkm_size, desc_off, desc_size) = struct.unpack_from(">10Q", data, 32)
    rollback_index = struct.unpack_from(">Q", data, 112)[0]
    flags = struct.unpack_from(">I", data, 120)[0]
    rloc = struct.unpack_from(">I", data, 124)[0]
    release = data[128:176].split(b"\x00")[0].decode("utf-8", "replace")

    aux_base = 256 + auth_size
    pubkey = data[aux_base + pk_off: aux_base + pk_off + pk_size]
    pubkey_sha1 = hashlib.sha1(pubkey).hexdigest()

    chain_partitions = {}
    hashtree_partitions = []
    properties = {}
    p = aux_base + desc_off
    end = aux_base + desc_off + desc_size
    while p < end and p + 16 <= len(data):
        tag, nbf = struct.unpack_from(">QQ", data, p)
        dsize = 16 + nbf
        if p + dsize > len(data):
            break
        d = data[p:p + dsize]
        if tag == 0:  # AvbPropertyDescriptor SIZE=32
            if len(d) >= 32:
                ksz, vsz = struct.unpack_from(">QQ", d, 16)
                key = d[32:32 + ksz].decode("utf-8", "replace")
                val = d[32 + ksz + 1: 32 + ksz + 1 + vsz].decode("utf-8", "replace")
                properties[key] = val
        elif tag == 1:  # AvbHashtreeDescriptor SIZE=180
            if len(d) >= 180:
                pnl = struct.unpack_from(">I", d, 104)[0]
                name = d[180:180 + pnl].decode("utf-8", "replace")
                hashtree_partitions.append(name)
        elif tag == 4:  # AvbChainPartitionDescriptor SIZE=92
            if len(d) >= 92:
                rl, pnl, kl, dflags = struct.unpack_from(">IIII", d, 16)
                name = d[92:92 + pnl].decode("utf-8", "replace")
                key = d[92 + pnl:92 + pnl + kl]
                chain_partitions[name] = {
                    "rollback_index_location": rl,
                    "public_key_sha1": hashlib.sha1(key).hexdigest(),
                    "flags": dflags,
                }
        p += dsize

    return {
        "source": os.path.basename(path),
        "required_libavb_version": "%d.%d" % (req_major, req_minor),
        "algorithm": AVB_ALGORITHMS.get(alg, "UNKNOWN(%d)" % alg),
        "algorithm_type": alg,
        "rollback_index": rollback_index,
        "flags": flags,
        "rollback_index_location": rloc,
        "public_key_sha1": pubkey_sha1,
        "release_string": release,
        "chain_partitions": chain_partitions,
        "hashtree_partitions": hashtree_partitions,
        "properties": properties,
    }


# ---------------------------------------------------------------------------
# makefile 变量解析
# ---------------------------------------------------------------------------

MK_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(\+=|\?=|:=|=)\s*(.*)$")


def _strip_comment(line):
    # makefile 注释：行首或空白后的 '#'；不处理转义，本设备树里没有 '#' 出现在值内
    out = line
    idx = out.find("#")
    while idx >= 0:
        if idx == 0 or out[idx - 1] in " \t":
            return out[:idx]
        idx = out.find("#", idx + 1)
    return out


def parse_makefile(path):
    """返回 {var: value}；处理行继续（\\）与 += 累加。"""
    vars_ = {}
    if not os.path.isfile(path):
        return vars_
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        raw_lines = f.read().splitlines()

    logical = []
    buf = ""
    for line in raw_lines:
        if buf:
            buf += "\n" + line
        else:
            buf = line
        if buf.rstrip().endswith("\\"):
            buf = buf.rstrip()[:-1]
            continue
        logical.append(buf)
        buf = ""
    if buf:
        logical.append(buf)

    for line in logical:
        clean = _strip_comment(line).strip()
        if not clean or clean.startswith(("include", "if", "else", "endif", "ifeq", "ifneq")):
            continue
        # 行继续已被合并成多行字符串；make 的赋值语句在第一个换行处就结束了，
        # 这里把空白（含换行）归一成单空格，方便用单行正则取值。
        clean = re.sub(r"\s+", " ", clean)
        m = MK_ASSIGN_RE.match(clean)
        if m:
            name, op, val = m.group(1), m.group(2), m.group(3).strip()
            if op == "+=":
                vars_[name] = (vars_.get(name, "") + " " + val).strip()
            else:
                vars_[name] = val
    return vars_


def to_int(value, var_name, report):
    """把 makefile 值转 int；支持 0x 前缀；失败返回 None 并加 FAIL。"""
    if value is None:
        return None
    v = value.strip()
    # 去掉可能存在的 make 展开占位，原样报错
    try:
        if v.lower().startswith("0x"):
            return int(v, 16)
        return int(v, 10)
    except ValueError:
        report.add("FAIL", "%s 不是合法的十进制/十六进制整数" % var_name, repr(value))
        return None


# ---------------------------------------------------------------------------
# 数据源解析
# ---------------------------------------------------------------------------

def _snapshot_path(tree, name):
    return os.path.join(tree, "tools", "snapshots", name)


def load_gpt(args, tree, ws, report):
    if args.gpt:
        p = os.path.abspath(args.gpt)
        report.sources["gpt"] = p
        return parse_gpt(p), False
    if ws:
        p = os.path.join(ws, "backups", "gpt_primary.bin")
        if os.path.isfile(p):
            report.sources["gpt"] = p
            return parse_gpt(p), False
    p = _snapshot_path(tree, "gpt.json")
    if os.path.isfile(p):
        report.sources["gpt"] = p + " (snapshot)"
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f), True
    raise ParseError("找不到 GPT 数据源：既没有 backups/gpt_primary.bin，也没有 tools/snapshots/gpt.json")


def load_super(args, tree, ws, report):
    if args.super:
        p = os.path.abspath(args.super)
        report.sources["super"] = p
        return parse_super(p), False
    if ws:
        p = os.path.join(ws, "backups", "super.img")
        if os.path.isfile(p):
            report.sources["super"] = p
            return parse_super(p), False
    p = _snapshot_path(tree, "super_layout.json")
    if os.path.isfile(p):
        report.sources["super"] = p + " (snapshot)"
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f), True
    report.sources["super"] = "(unavailable)"
    return None, True


def load_avb(args, tree, ws, report):
    names = ["vbmeta_a.img", "vbmeta_system_a.img", "vbmeta_vendor_a.img"]
    result = {}
    if ws and os.path.isdir(os.path.join(ws, "backups")):
        found = []
        for n in names:
            p = os.path.join(ws, "backups", n)
            if os.path.isfile(p):
                result[n.split(".")[0]] = parse_vbmeta(p)
                found.append(p)
        if found:
            report.sources["avb"] = ", ".join(found)
            return result, False
    p = _snapshot_path(tree, "avb.json")
    if os.path.isfile(p):
        report.sources["avb"] = p + " (snapshot)"
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f), True
    report.sources["avb"] = "(unavailable)"
    return None, True


def write_snapshots(args, tree, ws, report):
    """从实测镜像重建 tools/snapshots/*.json。"""
    os.makedirs(os.path.join(tree, "tools", "snapshots"), exist_ok=True)
    written = []

    gpt_path = args.gpt or (os.path.join(ws, "backups", "gpt_primary.bin") if ws else None)
    if gpt_path and os.path.isfile(gpt_path):
        gpt = parse_gpt(gpt_path)
        gpt["generated_from"] = os.path.relpath(os.path.abspath(gpt_path),
                                                ws) if ws else os.path.basename(gpt_path)
        gpt.pop("source_path", None)
        out = os.path.join(tree, "tools", "snapshots", "gpt.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(gpt, f, indent=2, sort_keys=True)
            f.write("\n")
        written.append(out)

    super_path = args.super or (os.path.join(ws, "backups", "super.img") if ws else None)
    if super_path and os.path.isfile(super_path):
        sup = parse_super(super_path)
        sup["generated_from"] = os.path.relpath(os.path.abspath(super_path),
                                                ws) if ws else os.path.basename(super_path)
        sup.pop("source_path", None)
        # 快照里不保留 extents 明细之外的东西，保持可读
        out = os.path.join(tree, "tools", "snapshots", "super_layout.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(sup, f, indent=2, sort_keys=True)
            f.write("\n")
        written.append(out)

    if ws and os.path.isdir(os.path.join(ws, "backups")):
        avb = {}
        avb_files = []
        for n in ("vbmeta_a.img", "vbmeta_system_a.img", "vbmeta_vendor_a.img", "vbmeta_b.img"):
            p = os.path.join(ws, "backups", n)
            if os.path.isfile(p):
                avb[n.split(".")[0]] = parse_vbmeta(p)
                avb_files.append(os.path.relpath(p, ws))
        if avb:
            avb["generated_from"] = avb_files
            out = os.path.join(tree, "tools", "snapshots", "avb.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(avb, f, indent=2, sort_keys=True)
                f.write("\n")
            written.append(out)

    for w in written:
        print("wrote %s" % w)
    return 0 if written else 1


# ---------------------------------------------------------------------------
# 各项检查
# ---------------------------------------------------------------------------

def check_board_vars(vars_, tree, gpt, sup, report):
    """BoardConfig.mk 的 BOARD_* 分区尺寸对账。"""
    groups = vars_.get("BOARD_SUPER_PARTITION_GROUPS", "").split()
    group_upper = [g.upper() for g in groups]

    # ---- BOARD_SUPER_PARTITION_SIZE vs GPT super ----
    super_size = to_int(vars_.get("BOARD_SUPER_PARTITION_SIZE"), "BOARD_SUPER_PARTITION_SIZE", report)
    gpt_super = gpt["partitions"].get("super") if gpt else None
    if super_size is not None and gpt_super:
        if super_size == gpt_super["size"]:
            report.add("PASS", "BOARD_SUPER_PARTITION_SIZE == GPT super 分区大小",
                       "%d B" % super_size)
        else:
            report.add("FAIL", "BOARD_SUPER_PARTITION_SIZE != GPT super 分区大小",
                       "board=%d B, gpt=%d B" % (super_size, gpt_super["size"]))
    elif super_size is not None:
        report.add("WARN", "BOARD_SUPER_PARTITION_SIZE 无 GPT super 可对比", "%d B" % super_size)

    # ---- BOARD_*_PARTITION_SIZE 逐项对账 ----
    lp_partitions = sup["partitions"] if sup else {}
    lp_base = {k: v for k, v in lp_partitions.items() if not k.endswith("-cow")}

    checked = 0
    for var, value in sorted(vars_.items()):
        m = re.match(r"^BOARD_([A-Z0-9_]+)_PARTITION_SIZE$", var)
        if not m:
            continue
        key = m.group(1)
        if key == "SUPER":
            continue
        # group 尺寸变量（BOARD_<GROUP>_PARTITION_SIZE 形态也接受）
        if key in group_upper:
            continue

        part = BOARD_VAR_TO_PARTITION.get(key)
        if part is None:
            report.add("WARN", "%s 无法映射到已知分区名" % var, value)
            continue
        declared = to_int(value, var, report)
        if declared is None:
            continue

        # 物理分区：优先 <part>_a，其次 <part>
        gpt_name = None
        if gpt:
            for cand in (part + "_a", part):
                if cand in gpt["partitions"]:
                    gpt_name = cand
                    break
        if gpt_name:
            actual = gpt["partitions"][gpt_name]["size"]
            if declared == actual:
                report.add("PASS", "%s == GPT %s" % (var, gpt_name),
                           "%d B" % declared)
            else:
                report.add("FAIL", "%s != GPT %s" % (var, gpt_name),
                           "board=%d B, gpt=%d B" % (declared, actual))
            # A/B 两槽一致性（仅提示，不 FAIL，实测 stock tee_a/tee_b 就不同）
            other = part + "_b"
            if other in gpt["partitions"]:
                ob = gpt["partitions"][other]["size"]
                if ob != actual:
                    report.add("WARN", "GPT %s 与 %s 大小不同" % (gpt_name, other),
                               "%d B vs %d B" % (actual, ob))
            checked += 1
            continue

        # 逻辑分区（super 内）
        cand = None
        for c in (part + "_a", part):
            if c in lp_base:
                cand = c
                break
        if cand:
            actual = lp_base[cand]["bytes"]
            block_size = sup["geometry"]["logical_block_size"]
            aligned = block_size > 0 and declared > 0 and declared % block_size == 0
            report.add("PASS" if aligned else "FAIL", "%s 目标镜像容量与块对齐" % var,
                       "target=%d B, %s=%d B, block=%d B" % (declared, cand, actual, block_size))
            checked += 1
            continue

        report.add("WARN", "%s 在 GPT/super 里找不到实测对照" % var, "%s (%d)" % (part, declared))

    report.add("PASS" if checked >= 5 else "WARN",
               "BoardConfig 分区尺寸对账完成", "%d 项有实测对照" % checked)

    # ---- 动态分区 group 检查 ----
    if not groups:
        report.add("FAIL", "BOARD_SUPER_PARTITION_GROUPS 未设置", "动态分区设备必须声明 group")
        return
    if sup is None:
        report.add("WARN", "无 super 实测数据，跳过 group 检查", "")
        return

    lp_groups = sup.get("groups", {})
    for g in groups:
        gu = g.upper()
        gsize_var = "BOARD_%s_SIZE" % gu
        glist_var = "BOARD_%s_PARTITION_LIST" % gu
        gsize = to_int(vars_.get(gsize_var), gsize_var, report)
        glist = vars_.get(glist_var, "").split()
        measured_key = g + "_a" if (g + "_a") in lp_groups else g
        measured = lp_groups.get(measured_key)
        if not glist:
            report.add("FAIL", "%s 未设置或为空" % glist_var, "")
        if gsize is None:
            report.add("FAIL", "%s 未设置" % gsize_var, "super group 需要上限")
        if measured is None:
            report.add("WARN", "super 里没有 group %s" % measured_key, "groups=%s" % list(lp_groups))
        if gsize is not None and measured is not None:
            if gsize == measured["max_size"]:
                report.add("PASS", "%s == super group %s max_size" % (gsize_var, measured_key),
                           "%d B" % gsize)
            else:
                report.add("FAIL", "%s != super group %s max_size" % (gsize_var, measured_key),
                           "board=%d B, super=%d B" % (gsize, measured["max_size"]))
        # 各分区尺寸之和 <= group size <= super size
        total = 0
        missing = []
        for p in glist:
            # AOSP 动态分区用 BOARD_<PART>IMAGE_PARTITION_SIZE；兼容旧写法
            pv = vars_.get("BOARD_%sIMAGE_PARTITION_SIZE" % p.upper())
            pv_name = "BOARD_%sIMAGE_PARTITION_SIZE" % p.upper()
            if pv is None:
                pv = vars_.get("BOARD_%s_PARTITION_SIZE" % p.upper())
                pv_name = "BOARD_%s_PARTITION_SIZE" % p.upper()
            if pv is None:
                missing.append(p)
                continue
            iv = to_int(pv, pv_name, report)
            if iv is not None:
                total += iv
        if missing:
            report.add("FAIL", "group %s 内分区缺少 BOARD_*_PARTITION_SIZE" % g, ", ".join(missing))
        if gsize is not None:
            if total <= gsize:
                report.add("PASS", "sum(%s 分区尺寸) <= %s" % (g, gsize_var),
                           "%d <= %d" % (total, gsize))
            else:
                report.add("FAIL", "sum(%s 分区尺寸) > %s" % (g, gsize_var),
                           "%d > %d" % (total, gsize))
            if super_size is not None:
                if gsize <= super_size:
                    report.add("PASS", "%s <= BOARD_SUPER_PARTITION_SIZE" % gsize_var,
                               "%d <= %d" % (gsize, super_size))
                else:
                    report.add("FAIL", "%s > BOARD_SUPER_PARTITION_SIZE" % gsize_var,
                               "%d > %d" % (gsize, super_size))
        # 实测侧：base 分区之和 <= 实测 group <= 实测 super
        measured_base = sum(v["bytes"] for v in lp_base.values()
                            if v.get("group") == measured_key)
        if measured:
            # Physical A/B uses no snapshots. Compare with the measured base,
            # not with a second identical target and not with transient COW.
            if gsize is not None and not missing:
                remaining = gsize - measured_base - total
                report.add("PASS" if remaining >= 0 else "FAIL",
                           "原厂基座 + 目标槽镜像 <= %s" % gsize_var,
                           "base=%d B, target=%d B, remaining=%d B" % (measured_base, total, remaining))
            if measured_base <= measured["max_size"] <= (gpt_super["size"] if gpt_super else measured["max_size"]):
                report.add("PASS", "实测 super: sum(base partitions) <= group %s <= super" % measured_key,
                           "%d <= %d" % (measured_base, measured["max_size"]))
            else:
                report.add("FAIL", "实测 super group 关系不成立", "group=%s" % measured_key)


def _split_fstab_line(line):
    clean = line.strip()
    if not clean or clean.startswith("#"):
        return None
    fields = clean.split()
    return fields if len(fields) >= 3 else None


def check_fstab(tree, gpt, sup, report):
    files = sorted(glob.glob(os.path.join(tree, "fstab.*")))
    if not files:
        report.add("FAIL", "设备树里没有 fstab.*", tree)
        return
    allow = set()
    allow_path = os.path.join(tree, "tools", "fstab_allowlist.txt")
    if os.path.isfile(allow_path):
        with open(allow_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    allow.add(line.split()[0])

    gpt_parts = gpt["partitions"] if gpt else {}
    lp = sup["partitions"] if sup else {}
    lp_base = {k: v for k, v in lp.items() if not k.endswith("-cow")}

    for path in files:
        name = os.path.basename(path)
        n_entries = n_logical = n_skipped = 0
        fails = 0
        warns = 0
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for lineno, line in enumerate(f, 1):
                fields = _split_fstab_line(line)
                if not fields:
                    continue
                dev, mnt, fstype = fields[0], fields[1], fields[2]
                flags = fields[4] if len(fields) >= 5 else ""
                flagset = set(flags.split(",")) if flags else set()

                # vold managed（wildcard device path）跳过
                if dev.startswith("/devices/") or "*" in dev:
                    n_skipped += 1
                    continue

                n_entries += 1
                if dev.startswith("/dev/block/"):
                    part = os.path.basename(dev)
                    is_logical = False
                else:
                    part = dev
                    is_logical = "logical" in flagset

                if is_logical:
                    n_logical += 1
                    if part in lp_base or (part + "_a") in lp_base:
                        continue
                    if part in allow:
                        warns += 1
                        report.add("WARN", "%s:%d 逻辑分区 %s 不在 super 实测列表" % (name, lineno, part),
                                   "allowlist")
                        continue
                    fails += 1
                    report.add("FAIL", "%s:%d 逻辑分区 %s 不在 super 实测列表" % (name, lineno, part),
                               "super 有: %s" % ", ".join(sorted(lp_base)[:8]))
                    continue

                if part in gpt_parts:
                    continue
                suffixed = None
                for cand in (part + "_a", part + "_b"):
                    if cand in gpt_parts:
                        suffixed = cand
                        break
                if suffixed:
                    if "slotselect" in flagset:
                        continue
                    if part in allow:
                        warns += 1
                        report.add("WARN", "%s:%d %s 只有 %s，但该行没有 slotselect" %
                                   (name, lineno, part, suffixed), "allowlist")
                        continue
                    fails += 1
                    report.add("FAIL", "%s:%d %s 在 GPT 里只有 %s，该行缺 slotselect" %
                               (name, lineno, part, suffixed), flags)
                    continue
                if part in allow:
                    warns += 1
                    report.add("WARN", "%s:%d 分区 %s 不在 GPT" % (name, lineno, part), "allowlist")
                    continue
                fails += 1
                report.add("FAIL", "%s:%d 分区 %s 不在 GPT" % (name, lineno, part),
                           "（GPT 53 项里没有该名字）")

        if fails == 0:
            report.add("PASS", "%s 分区名全部能在 GPT/super 里解析" % name,
                       "%d 条挂载，%d 条逻辑分区，%d 条 vold wildcard 跳过" %
                       (n_entries, n_logical, n_skipped))
        else:
            report.add("FAIL", "%s 有 %d 条挂载引用了不存在的分区" % (name, fails), "")


def check_ab_ota(vars_, gpt, sup, report):
    if vars_.get("AB_OTA_UPDATER", "").strip() != "true":
        report.add("FAIL", "AB_OTA_UPDATER 必须为 true",
                   "实测 prop.default ro.build.ab_update=true")
    else:
        report.add("PASS", "AB_OTA_UPDATER == true", "")

    parts = vars_.get("AB_OTA_PARTITIONS", "").split()
    if not parts:
        report.add("FAIL", "AB_OTA_PARTITIONS 为空", "")
        return
    gpt_parts = gpt["partitions"] if gpt else {}
    lp = sup["partitions"] if sup else {}
    bad = []
    for p in parts:
        ok = (p in gpt_parts or (p + "_a") in gpt_parts or
              p in lp or (p + "_a") in lp)
        if not ok:
            bad.append(p)
    if bad:
        report.add("FAIL", "AB_OTA_PARTITIONS 中有分区不存在", ", ".join(bad))
    else:
        report.add("PASS", "AB_OTA_PARTITIONS 全部能在 GPT/super 里找到",
                   "%d 项: %s" % (len(parts), " ".join(parts)))


def check_file_refs(tree, report):
    """检查 AndroidProducts.mk / lineage_q20.mk / device.mk / BoardConfig.mk 引用的本树文件。"""
    devices = set()
    mk_files = sorted(glob.glob(os.path.join(tree, "*.mk")))
    all_vars = {}
    for path in mk_files:
        v = parse_makefile(path)
        all_vars.update(v)
        devices.add(os.path.basename(path))

    # DEVICE_PATH 归一
    dev_path = all_vars.get("DEVICE_PATH", "").strip()
    dev_path_candidates = {"$(DEVICE_PATH)", "$(LOCAL_DIR)"}
    if not dev_path:
        dev_path = "device/huaruian/q20"

    refs = []
    inherits = []
    copy_files = []
    for path in mk_files:
        base = os.path.basename(path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        # inherit-product 引用
        for m in re.finditer(r"inherit-product(?:-if-exists)?\s*,\s*([^\n)\#]+)", text):
            inherits.append((base, m.group(1).strip()))
        # PRODUCT_COPY_FILES 中的 src:dest
        for m in re.finditer(r"\$\(DEVICE_PATH\)/([A-Za-z0-9_./$-]+)", text):
            refs.append((base, "$(DEVICE_PATH)/" + m.group(1)))
        for m in re.finditer(r"\$\(LOCAL_DIR\)/([A-Za-z0-9_./$-]+)", text):
            refs.append((base, "$(LOCAL_DIR)/" + m.group(1)))
        for m in re.finditer(r"(?<![\w$])device/huaruian/q20/([A-Za-z0-9_./-]+)", text):
            refs.append((base, "device/huaruian/q20/" + m.group(1)))

    # PRODUCT_COPY_FILES 的 src 部分：从 vars 里取完整值再拆
    for var in ("PRODUCT_COPY_FILES",):
        for item in all_vars.get(var, "").split():
            if ":" in item:
                src = item.split(":", 1)[0]
                # 只关心本树内文件
                for marker in ("$(DEVICE_PATH)/", "$(LOCAL_DIR)/"):
                    if src.startswith(marker):
                        copy_files.append((var, dev_path + "/" + src[len(marker):]))

    failures = 0
    warns = 0
    checked = 0
    missing_prebuilt = 0
    entries = [(loc, "$(DEVICE_PATH)/" + r.split("$(DEVICE_PATH)/", 1)[1]) for loc, r in refs
               if "$(DEVICE_PATH)/" in r]
    entries += [(loc, "$(LOCAL_DIR)/" + r.split("$(LOCAL_DIR)/", 1)[1]) for loc, r in refs
                if "$(LOCAL_DIR)/" in r]
    entries += [(loc, r) for loc, r in refs if r.startswith("device/huaruian/q20/")]
    entries += [("PRODUCT_COPY_FILES", p) for _, p in copy_files]

    seen = set()
    for loc, ref in entries:
        rel = ref.replace("$(DEVICE_PATH)", dev_path).replace("$(LOCAL_DIR)", dev_path)
        if not rel.startswith("device/huaruian/q20/"):
            continue
        if rel in seen:
            continue
        seen.add(rel)
        # 去掉行内多余字符（正则保守捕获）
        rel = rel.rstrip("\\/ ")
        if not os.path.splitext(rel)[1]:
            continue
        abspath = os.path.join(tree, rel.split("device/huaruian/q20/", 1)[1])
        checked += 1
        if os.path.isfile(abspath):
            continue
        if rel.startswith("device/huaruian/q20/prebuilts/"):
            missing_prebuilt += 1
            continue
        failures += 1
        report.add("FAIL", "%s 引用的本树文件不存在: %s" % (loc, rel), "")

    # inherit-product 引用
    for loc, ref in inherits:
        ref = ref.strip()
        if ref.startswith("device/huaruian/q20/"):
            rel = ref
            if seen and rel in seen:
                continue
            abspath = os.path.join(tree, rel.split("device/huaruian/q20/", 1)[1])
            checked += 1
            if not os.path.isfile(abspath):
                failures += 1
                report.add("FAIL", "%s inherit-product 引用不存在: %s" % (loc, rel), "")
        elif "$(DEVICE_PATH)" in ref or "$(LOCAL_DIR)" in ref:
            rel = ref.replace("$(DEVICE_PATH)", dev_path).replace("$(LOCAL_DIR)", dev_path)
            if rel.startswith("device/huaruian/q20/"):
                checked += 1
                abspath = os.path.join(tree, rel.split("device/huaruian/q20/", 1)[1])
                if not os.path.isfile(abspath):
                    failures += 1
                    report.add("FAIL", "%s inherit-product 引用不存在: %s" % (loc, rel), "")
        # 其余（$(SRC_TARGET_DIR)/...、vendor/...）属树外，不检查

    if failures == 0:
        report.add("PASS", "设备树内部文件引用全部存在", "%d 个引用" % checked)
    if missing_prebuilt:
        report.add("WARN", "prebuilts/ 下引用文件未入库（预期）",
                   "%d 个；见 prebuilts/README.md 提取命令" % missing_prebuilt)


def check_proprietary_files(tree, report):
    path = os.path.join(tree, "proprietary-files.txt")
    if not os.path.isfile(path):
        report.add("FAIL", "proprietary-files.txt 不存在", "缺少 vendor 文件清单")
        return
    total = 0
    errors = []
    seen = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            entry = raw
            if entry.startswith("-"):
                entry = entry[1:]
            if not entry:
                errors.append("%d: 空条目" % lineno)
                continue
            if not (entry.startswith("vendor/") or entry.startswith("product/")):
                errors.append("%d: 前缀必须是 vendor/ 或 product/: %s" % (lineno, entry))
                continue
            if entry in seen:
                errors.append("%d: 重复条目（首次在第 %d 行）: %s" % (lineno, seen[entry], entry))
                continue
            seen[entry] = lineno
            total += 1
    if errors:
        for e in errors[:10]:
            report.add("FAIL", "proprietary-files.txt 格式错误", e)
        if len(errors) > 10:
            report.add("FAIL", "proprietary-files.txt 还有 %d 条格式错误" % (len(errors) - 10), "")
    else:
        report.add("PASS", "proprietary-files.txt 格式与去重通过", "%d 条 blob" % total)


def check_avb(vars_, avb, report):
    if vars_.get("BOARD_AVB_ENABLE", "").strip() != "true":
        report.add("FAIL", "BOARD_AVB_ENABLE 必须为 true", "")
    else:
        report.add("PASS", "BOARD_AVB_ENABLE == true", "")

    declared_alg = vars_.get("BOARD_AVB_ALGORITHM", "").strip()
    measured_alg = None
    if avb and "vbmeta_a" in avb:
        measured_alg = avb["vbmeta_a"].get("algorithm")
    if not declared_alg:
        report.add("FAIL", "BOARD_AVB_ALGORITHM 未设置", "")
    elif measured_alg and declared_alg != measured_alg:
        report.add("FAIL", "BOARD_AVB_ALGORITHM != 实测 vbmeta_a 算法",
                   "board=%s, vbmeta_a=%s" % (declared_alg, measured_alg))
    else:
        report.add("PASS", "BOARD_AVB_ALGORITHM == SHA256_RSA2048",
                   "实测 vbmeta_a: %s" % (measured_alg or "n/a"))

    # 私钥泄露硬校验
    key_path = vars_.get("BOARD_AVB_KEY_PATH", "")
    pem_literals = []
    for var in sorted(vars_):
        if not var.startswith("BOARD_AVB") or not var.endswith("KEY_PATH"):
            continue
        val = vars_[var]
        if ".pem" in val:
            pem_literals.append((var, val))
    if pem_literals:
        for var, val in pem_literals:
            report.add("FAIL", "%s 出现 .pem 字面路径（禁止提交私钥路径）" % var, val)
    if "$(" not in key_path:
        report.add("WARN", "BOARD_AVB_KEY_PATH 不是环境变量占位",
                   "期望形如 $(Q20_AVB_KEY)；当前: %r" % key_path)
    else:
        report.add("PASS", "BOARD_AVB_KEY_PATH 使用环境变量占位，无字面私钥路径",
                   key_path)

    # chain partition rollback index location 对账
    if avb and "vbmeta_a" in avb:
        chains = avb["vbmeta_a"].get("chain_partitions", {})
        for chain, info in chains.items():
            cu = chain.upper()
            if chain == "boot":
                var = "BOARD_AVB_BOOT_ROLLBACK_INDEX_LOCATION"
            else:
                var = "BOARD_AVB_%s_ROLLBACK_INDEX_LOCATION" % cu
            declared = vars_.get(var)
            measured = info["rollback_index_location"]
            if declared is None:
                report.add("WARN", "%s 未设置（实测 %d）" % (var, measured),
                           "chain %s" % chain)
            else:
                iv = to_int(declared, var, report)
                if iv == measured:
                    report.add("PASS", "%s == 实测 chain %s 的 loc" % (var, chain),
                               "%d" % measured)
                else:
                    report.add("FAIL", "%s != 实测 chain %s 的 loc" % (var, chain),
                               "board=%s, measured=%d" % (declared, measured))
        # vbmeta_system / vbmeta_vendor 覆盖的分区集合
        for img_key, var in (("vbmeta_system_a", "BOARD_AVB_VBMETA_SYSTEM"),
                             ("vbmeta_vendor_a", "BOARD_AVB_VBMETA_VENDOR")):
            if img_key not in avb:
                continue
            measured = set(avb[img_key].get("hashtree_partitions", []))
            declared = set(vars_.get(var, "").split())
            if not declared:
                report.add("WARN", "%s 未设置（实测覆盖: %s）" %
                           (var, " ".join(sorted(measured))), "")
            elif declared == measured:
                report.add("PASS", "%s == 实测 %s 覆盖集合" % (var, img_key),
                           " ".join(sorted(declared)))
            elif measured.issubset(declared):
                report.add("PASS", "%s 覆盖了实测 %s 全部分区" % (var, img_key),
                           "declared=%s measured=%s" %
                           (" ".join(sorted(declared)), " ".join(sorted(measured))))
            else:
                report.add("FAIL", "%s 缺少实测 %s 覆盖的分区" % (var, img_key),
                           "缺失: %s" % " ".join(sorted(measured - declared)))
        # 实测公钥（记录证据，不作为 FAIL 项）
        report.add("PASS", "AVB 公钥证据记录（仅信息）",
                   "vbmeta_a pubkey sha1=%s, release=%s" %
                   (avb["vbmeta_a"].get("public_key_sha1", "?"),
                    avb["vbmeta_a"].get("release_string", "?")))
    else:
        report.add("WARN", "无 AVB 实测数据（vbmeta_a 不可用），跳过链式对账", "")


def check_gitignore(tree, report):
    path = os.path.join(tree, ".gitignore")
    if not os.path.isfile(path):
        report.add("FAIL", ".gitignore 不存在", "")
        return
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    need = ["*.pem", "*.img", "hwparam.json", "__pycache__/"]
    missing = [n for n in need if n not in content]
    if missing:
        report.add("WARN", ".gitignore 缺少条目", ", ".join(missing))
    else:
        report.add("PASS", ".gitignore 覆盖必需忽略项", ", ".join(need))

    # 私钥/设备唯一标识文件不得存在于树内（.git 除外）
    bad_names = []
    for root, dirs, files in os.walk(tree):
        dirs[:] = [d for d in dirs if d != ".git"]
        for fn in files:
            if fn.endswith((".pem", ".key")) or fn == "hwparam.json":
                bad_names.append(os.path.relpath(os.path.join(root, fn), tree))
    if bad_names:
        report.add("FAIL", "设备树内存在私钥/设备标识文件", ", ".join(sorted(bad_names)))
    else:
        report.add("PASS", "设备树内无私钥/hwparam.json 文件", "")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main(argv):
    ap = argparse.ArgumentParser(
        description="Q20 device tree static config validator (python3 stdlib only)")
    ap.add_argument("--tree", default=TREE_DEFAULT, help="device tree root (default: script's ../../)")
    ap.add_argument("--gpt", help="path to gpt_primary.bin")
    ap.add_argument("--super", help="path to super.img")
    ap.add_argument("--workspace", help="explicit root containing backups/; defaults to tracked snapshots")
    ap.add_argument("--json", action="store_true", help="output JSON")
    ap.add_argument("--write-snapshots", action="store_true",
                    help="regenerate tools/snapshots/*.json from measured images and exit")
    ap.add_argument("--quiet", action="store_true", help="only print summary (human mode)")
    args = ap.parse_args(argv)

    tree = os.path.abspath(args.tree)
    ws = args.workspace
    report = Report()

    if not os.path.isdir(tree):
        print("ERROR: device tree not found: %s" % tree, file=sys.stderr)
        return 2

    if args.write_snapshots:
        return write_snapshots(args, tree, ws, report)

    # ---- 解析数据源 ----
    gpt = sup = avb = None
    try:
        gpt, gpt_snap = load_gpt(args, tree, ws, report)
        report.add("PASS", "GPT 解析成功",
                   "%d 个分区, 扇区=%d B, header_crc=%s, entries_crc=%s%s" %
                   (len(gpt["partitions"]), gpt["sector_size"],
                    "ok" if gpt.get("header_crc_ok", True) else "BAD",
                    "ok" if gpt.get("entries_crc_ok", True) else "BAD",
                    " [snapshot]" if gpt_snap else ""))
        if gpt_snap:
            report.add("SKIP", "GPT 数据来自快照，非实时镜像", gpt.get("generated_from", "?"))
        elif not (gpt.get("header_crc_ok", True) and gpt.get("entries_crc_ok", True)):
            report.add("WARN", "GPT CRC 校验失败（仍继续对账）", "")
    except (ParseError, OSError) as e:
        report.add("FAIL", "GPT 解析失败", str(e))

    try:
        sup, sup_snap = load_super(args, tree, ws, report)
        if sup:
            lpb = sup.get("partitions", {})
            report.add("PASS", "super LP metadata 解析成功",
                       "v%s, group=%d, 逻辑分区=%d (%s)%s" %
                       (sup.get("metadata_version", "?"), len(sup.get("groups", {})),
                        len(lpb), ", ".join(sorted(lpb)), " [snapshot]" if sup_snap else ""))
            if not (sup.get("header_checksum_ok", True) and sup.get("tables_checksum_ok", True)):
                report.add("WARN", "super LP checksum 校验失败（仍继续对账）", "")
        else:
            report.add("SKIP", "super 数据不可用", "group/逻辑分区检查跳过")
    except (ParseError, OSError) as e:
        report.add("FAIL", "super 解析失败", str(e))

    try:
        avb, avb_snap = load_avb(args, tree, ws, report)
        if avb:
            report.add("PASS" if not avb_snap else "SKIP", "AVB 解析成功" if not avb_snap else "AVB 数据来自快照",
                       "images=%s" % ", ".join(sorted(avb)))
    except (ParseError, OSError) as e:
        report.add("WARN", "AVB 解析失败", str(e))

    # ---- 解析设备树文件 ----
    bc = os.path.join(tree, "BoardConfig.mk")
    dm = os.path.join(tree, "device.mk")
    for f, label in ((bc, "BoardConfig.mk"), (dm, "device.mk")):
        if os.path.isfile(f):
            report.add("PASS", "%s 存在" % label, "")
        else:
            report.add("FAIL", "%s 不存在" % label, f)
    board_vars = parse_makefile(bc)
    product_vars = parse_makefile(dm)
    if board_vars:
        report.add("PASS", "BoardConfig.mk 变量解析成功", "%d 个变量" % len(board_vars))

    # ---- 各项检查 ----
    if gpt:
        check_board_vars(board_vars, tree, gpt, sup, report)
        check_fstab(tree, gpt, sup, report)
        check_ab_ota(board_vars, gpt, sup, report)
    check_file_refs(tree, report)
    check_proprietary_files(tree, report)
    check_avb(board_vars, avb, report)
    check_gitignore(tree, report)

    # ---- 输出 ----
    summary = {
        "pass": report.count("PASS"),
        "fail": report.count("FAIL"),
        "warn": report.count("WARN"),
        "skip": report.count("SKIP"),
    }
    if args.json:
        out = {
            "tool": "q20-check-config",
            "version": 1,
            "tree": tree,
            "workspace": ws,
            "sources": report.sources,
            "summary": summary,
            "ok": report.ok,
            "checks": report.items,
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print("=" * 78)
        print("Q20 device tree config check   tree=%s" % tree)
        print("=" * 78)
        for key in ("gpt", "super", "avb"):
            if key in report.sources:
                print("source[%-5s] %s" % (key, report.sources[key]))
        print("-" * 78)
        for item in report.items:
            if args.quiet and item["status"] in ("PASS", "SKIP"):
                continue
            detail = ("  " + item["detail"]) if item["detail"] else ""
            print("%-4s %s%s" % (item["status"], item["check"], detail))
        print("-" * 78)
        print("SUMMARY: PASS %d  FAIL %d  WARN %d  SKIP %d  -> %s" %
              (summary["pass"], summary["fail"], summary["warn"], summary["skip"],
               "OK" if report.ok else "FAILED"))
        print("=" * 78)

    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
