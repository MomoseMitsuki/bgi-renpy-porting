"""Static extraction for Amazing Grace and Magical Charming, kept version-local."""
from __future__ import annotations

import ast
from collections import Counter, defaultdict
import json
import re

from bgi_extract import (digest, direct_name, distinct, inspect_body, new_item, require)


def functions(index):
    return {n.name:(path,n) for _,path,_,tree in index.python_blocks()
            for n in tree.body if isinstance(n,ast.FunctionDef)}


def branches(fn, arg, names=(), alternatives=None):
    out = {}
    for n in sorted((x for x in ast.walk(fn) if isinstance(x,ast.If)),key=lambda x:x.lineno):
        for cond in ast.walk(n.test):
            if isinstance(cond,ast.Compare) and direct_name(cond.left)==arg and isinstance(
                    cond.ops[0],(ast.Eq,ast.In)):
                for value in ast.walk(cond.comparators[0]):
                    if isinstance(value,ast.Constant) and type(value.value)==str:
                        out.setdefault(value.value,n)
                        if alternatives is not None and out[value.value] is not n:
                            alternatives[value.value].append(n)
            elif (isinstance(cond,ast.Call) and direct_name(cond.func)==arg+".startswith"
                  and len(cond.args)==1):
                prefix = ast.literal_eval(cond.args[0])
                for value in names:
                    if value.startswith(prefix):
                        out.setdefault(value,n)
    return out


def line_at(index,path,text):
    return index.ref(path,next(i for i,l in enumerate(index.read(path).splitlines(),1) if text in l))


def aliases(name):
    if re.fullmatch(r"slct_f_[0-9a-f]{3}",name):
        return [name[5:],"slct_::"+name[5:]]
    m = re.fullmatch(r"(\w+?)_(?:::|_)(f_\w+)",name)
    if not m:
        return []
    return [s for s in (m[2],m[1]+"_::"+m[2],m[1]+"__"+m[2]) if s!=name]


def targets(index, item, fns, body):
    inspect_body(item,body,"a")
    # Ren'Py includes indirect dispatch via globals().get("moka_execute_...").
    calls = [v.value for node in body for v in ast.walk(node) if isinstance(v,ast.Constant)
             and isinstance(v.value,str) and v.value.startswith("moka_") and v.value in fns]
    item["trace"] = distinct([s for s in item["trace"] if s not in ("globals","callable","executor","BgiError")]+calls)
    for name in item["trace"]:
        if name in fns:
            path,fn = fns[name]
            item["evidence"].append([name,index.ref(path,fn.lineno)])


GRACE_LOWER = {
    "jmp":("if op == 'jmp':","以末项为目标，生成章内 jump。"),
    "jc":("elif op == 'jc':","比较条件和预期真值，按需取反后跳转。"),
    "f_0e4":("elif op == 'f_0e4':","计算表达式后写入本作 ag_flags 字典。"),
    "f_SetGlobalFlag":("elif op == 'f_SetGlobalFlag':","将进度写入 persistent.progress，区别于本次运行的 ag_flags。"),
    "f_0f6":("elif op == 'f_0f6':","以目标章名和符号查入口，由紧邻的 f_CallScript 或 f_0f3 决定调用或跳转。"),
    "f_CallScript":("if events[index+1][2]=='f_CallScript':","消费前一条 f_0f6 的目标，生成带固定返回点的 call。"),
    "f_0f3":("assert events[index+1][2]=='f_0f3'","使用前一条 f_0f6 的目标直接跳转。"),
    "ret":("elif op in ('ret',","返回上层 Ren’Py 调用点。"),
    "f_0f4":("elif op in ('ret',","在本作有效故事段内与 ret 一同生成 return。"),
    "f_0f5":("elif op in ('ret',","在本作有效故事段内与 ret 一同生成 return。"),
    "_SelectEx":("if op=='_SelectEx':","从末项数组取选项译文，交给 ag_select，选择结果写入 ag_choice。"),
    "SelectEx2":("elif op=='SelectEx2':","按第 2 项给出的数量读取『译文键、标志』成对字段。"),
    "SelectPaintingEx":("choices = [(translation[args[i+1]]","按第 1 项给出的数量读取『画作、译文键、标志』三元组，画作名转小写。"),
}

GRACE_CONVERT = {
    "f_GetLocalFlag":("elif op in ['f_GetLocalFlag'",1,"读取 ag_flags 对应索引，未写入时取 0。"),
    "f_0e1":("if kind == 'work':",1,"只接受工作区索引 0，读取 ag_choice。"),
    "f_01c":("if op == 'f_01c':",None,"弹出库函数名，按需附上选项数组，按实际名称继续转换。"),
    "f_07b":("elif op == 'f_07b':",3,"取第 2 个内嵌操作数为消息号，用于查译文。"),
    "f_0fe":("elif op == 'f_0fe':",2,"取栈中的行号并移除源文件字段，保留事件行号。"),
    "f_0f7":("for i,(_,_,op,a) in enumerate(events) if op=='f_0f7'",1,"从尾部的符号记录和下一条分支建立章节入口表。"),
    "eq":("elif op in ['eq'",2,"将栈顶两个表达式转换为相等比较。"),
    "lt":("elif op in ['eq'",2,"将栈顶两个表达式转换为小于比较。"),
    "bool_and":("elif op in ['eq'",2,"将两个子条件合并为逻辑与。"),
    "add":("elif op == 'add':",2,"在转换阶段对栈顶两个值做加法。"),
    "sub":("elif op == 'sub':",2,"在转换阶段对栈顶两个值做减法。"),
    "move":("elif op == 'move':",2,"将栈顶值收集到选项数组，并弹出目标项。"),
    "load_base":("elif op in ['load_base'",None,"本作转换器用 0 占位处理基址，限当前脚本形状。"),
    "push_base_offset":("elif op in ['load_base'",None,"基址偏移在转换器中以 0 占位。"),
    "store_base":("elif op == 'store_base':",1,"弹出一个栈值，转换器不保留独立的基址寄存器。"),
    "push_string":("if op == 'push_string':",1,"解码 JSON 字符串后压栈。"),
    "push_dword":("elif op == 'push_dword':",1,"按数字前缀解析整型立即数并压栈。"),
    "push_offset":("elif op == 'push_offset':",1,"将十六进制跳转偏移转换为整数并压栈。"),
    "nargs":("elif op == 'nargs':",1,"转换器读取参数个数标记，实际生成参数以事件和调用为准。"),
}


def grace(index):
    scripts = index.file_set(index.p["calls"])
    tool = index.root/"tools/story.py"
    dispatch = index.read_json(index.root/"reports/story_audit.json")["dispatch"]
    require(not dispatch["errors"], "剧情审计记录有错误")
    runtime = set(dispatch["counts"])
    fns = functions(index)
    handlers = {}
    for fname in ("ag_dispatch","ag_visual"):
        path,fn = fns[fname]
        for key,node in branches(fn,"op").items():
            require(key not in handlers,key)
            handlers[key] = path,node
    require(runtime==handlers.keys(),f"分派和审计不一致 {runtime ^ handlers.keys()}")
    before,raw,sites = defaultdict(Counter),Counter(),{}
    first_event = {}
    for path in scripts:
        generated = []
        for ln,line in enumerate(index.read(path).splitlines(),1):
            if line.strip().startswith("grace "):
                name,*args = json.loads(line.strip()[6:])
                generated.append(name)
                index.see(name,len(args),index.ref(path,ln))
        src = index.root/"disassembly"/(path.stem+".json")
        rows = index.read_json(src)
        require(rows[0][2]=="jmp",src)
        stop = rows[0][3][0]
        # Each address is the first string on the next line of the JSON event.
        lines = iter((i,l) for i,l in enumerate(index.read(src).splitlines(),1)
                     if l.startswith('  "') and re.fullmatch(r'  "[0-9a-fA-F]{6,}",',l))
        check = []
        for j,(address,_,name,args) in enumerate(rows):
            ln,addr_line = next(lines)
            require(addr_line.strip() == json.dumps(address)+',', (src,ln,address))
            if int(address,16)>=stop:
                break
            if not j or name=="label":
                continue
            first_event.setdefault(name,index.ref(src,ln))
            if name in runtime:
                check.append(name)
                before[name][len(args)]+=1
            else:
                require(name in GRACE_LOWER,(path,name))
                index.see(name,len(args),index.ref(src,ln))
        require(check==generated,f"{path} 事件顺序和生成命令不一致")
        asm = src.with_suffix(".txt")
        for ln,line in enumerate(index.read(asm).splitlines(),1):
            # The disassembly also contains failure paths beyond the entry table.
            address,_,insn = line.partition(" ")
            name = insn.partition("(")[0]
            if name in GRACE_CONVERT and (name=="f_0f7" or int(address,16)<stop):
                raw[name]+=1
                sites.setdefault(name,index.ref(asm,ln))
    require({k:sum(before[k].values()) for k in runtime}==dispatch["counts"],"审计计数不符")
    for key in sorted(runtime):
        path,node = handlers[key]
        n = dispatch["arity"][key]
        require(set(index.seen[key])=={n},f"{key} 参数变化")
        item = new_item("handler",key,index.ref(path,node.lineno),arity=n,status="grace 运行层分派")
        item["basis"] = "章节 grace 语句"
        item["aliases"] = aliases(key)
        index.apply_calls(item,key)
        item["evidence"].append(["转换前事件",first_event[key]])
        targets(index,item,fns,node.body)
        for helper in list(item["trace"]):
            if helper not in fns:
                continue
            subpath,fn = fns[helper]
            specific = branches(fn,"op").get(key)
            if specific:
                item["evidence"].append(["执行分支",index.ref(subpath,specific.lineno)])
                detail = {}
                inspect_body(detail,specific.body,"a")
                item["trace"] = distinct(item["trace"]+detail["trace"])
                if detail.get("unpack"):
                    item["unpack"] = detail["unpack"]
            if helper=="ag_sprite":
                for h in ["ag_flush","ag_control"]:
                    hp,hf = fns[h]
                    item["evidence"].append([h,index.ref(hp,hf.lineno)])
        if set(before[key])!={n}:
            item["conversion"] = "中间事件 "+" / ".join(map(str,sorted(before[key])))+f" 项 → grace {n} 项"
            require(key in {"f_PrintMessage","_SetSceneName"},key)
            item["evidence"].append(["重排",line_at(index,tool,"if op=='"+key+"':")])
        index.record(item)
    for key,(needle,effect) in GRACE_LOWER.items():
        require(index.seen.get(key),key)
        values = index.seen[key]
        item = new_item("control",key,line_at(index,tool,needle),
                        arity=next(iter(values)) if len(values)==1 else None,status="转换时生成 Ren’Py")
        item.update(effect=effect,basis="有效剧情段中间事件")
        if "Select" in key:
            item["evidence"].append(["选择画面",line_at(index,index.game/"ui/screens.rpy","screen ag_select(")])
            item["trace"] = ["ag_select","ag_choice"]
        if key in {"f_0f6","f_CallScript","f_0f3"}:
            item["trace"] = ["f_0f7"]
        index.apply_calls(item,key)
        index.record(item)
    for key,(needle,n,effect) in GRACE_CONVERT.items():
        require(raw[key],key)
        item = new_item("control",key,line_at(index,tool,needle),arity=n,status="转换器指令处理")
        item.update(effect=effect,calls=raw[key],basis="入口表" if key=="f_0f7" else "正文反汇编指令")
        item["evidence"].append(["指令样本",sites[key]])
        item["conversion"] = "参数按转换器消费的栈值或内嵌操作数计。动态栈和基址占位不推断长度。"
        index.record(item)
    # The episode scripts import SelectEx2 and SelectPaintingEx. Their library
    # instructions are separate from generated chapter calls and dispatches.
    selectlib = index.root/"disassembly/selectlib.txt"
    screens = index.game/"ui/screens.rpy"
    for name, arity, wrappers, implementation in (
            ("slct::f_164", 0, ["SelectEx2","SelectPaintingEx"], "def ag_choice_items("),
            ("slct::f_166", 1, ["SelectEx2","SelectPaintingEx"], "def ag_choice_items("),
            ("slct::f_160", 2, ["SelectEx2"], "screen ag_choices("),
            ("slct::f_16a", 17, ["SelectPaintingEx"], "screen ag_paintings("),
            ("f_StoreValueToLocalWork", 2, ["SelectEx2","SelectPaintingEx"], "screen ag_select(")):
        marker = " "+name+"()"
        sites = [i for i,row in enumerate(index.read(selectlib).splitlines(),1) if row.endswith(marker)]
        require(sites, name)
        entry = new_item("control",name,index.ref(selectlib,sites[0]),
                         arity=arity,status="选择库调用，移植合并到选项画面")
        entry.update(basis="selectlib 反汇编静态调用点",calls=len(sites),trace=wrappers)
        if "::" in name:
            entry["aliases"].append(name.split("::")[1])
        entry["evidence"].extend([["库内调用",index.ref(selectlib,n)] for n in sites[1:]])
        entry["evidence"].append(["移植处理",line_at(index,screens,implementation)])
        index.record(entry)
    gallery = index.root/"disassembly/setupforgallery.txt"
    marker = "grp_::f_40a()"
    name = "grp_::f_40a"
    item = new_item("control",name,line_at(index,tool,marker),status="转换时生成图鉴")
    item.update(calls=index.read(gallery).count(marker),basis="图鉴注册分隔指令",aliases=aliases(name),
                effect="以这条指令切分图鉴注册记录，提取分类、缩略图和关联图写入 catalog.json。")
    require(sum(map(len,index.read_json(index.game/"catalog.json")["pages"]))==item["calls"],"图鉴条目数变动")
    item["evidence"].append(["图鉴来源",line_at(index,gallery,marker)])
    index.record(item)
    index.metrics.update(chapters=len(scripts),dispatches=sum(dispatch["counts"].values()),
                         distinct_dispatches=len(runtime),lowered_events=sum(sum(index.seen[k].values()) for k in GRACE_LOWER),
                         catalog_entries=item["calls"])


# The generic statement dispatcher intentionally rejects these buffer operations.
# Use the adapters that preserve the original output references instead.
SPECIAL = {
    "native_card_deck":"moka_execute_card_deck","native_card_name":"moka_execute_card_helper",
    "native_card_random":"moka_random_cards_start","native_string_command":"moka_execute_string_command",
    "object_query":"moka_execute_object_query","registered_string":"moka_execute_registered_string",
    "system_output":"moka_execute_system_output",
}

# Local operation names, never a cross-version command mapping.
MOKA_OPS = {
    "bitmap_preload":"预加载位图","bsview_registration":"登记立绘鉴赏数据",
    "bustshot_position_helper":"查询立绘槽位或精灵位置","bustshot_position_work":"将对象位置写入工作区",
    "calendar_delta":"计算日期间隔","cancel_skipping":"取消快进","character_number":"检查角色是否存在",
    "clothes":"设置服装状态","depth_magnification":"按深度换算放大率","magnification_depth":"按放大率换算深度",
    "disabled_debug":"本作固定关闭的诊断入口","duration_input_028c":"设置输入时长参数",
    "effect_disable":"关闭画面特效","effect_enable":"启用画面滤镜或变形",
    "framework_array":"数组极值或排序操作","framework_clothes":"读取角色服装集合",
    "framework_forward":"转发至底层命令","framework_motion_outputs":"输出对象运动状态",
    "framework_option":"查询本作的演出开关","framework_order_outputs":"将对象顺序写入工作区",
    "framework_preload_bs":"预载角色立绘","framework_product":"转入 Product 的角色或文件名处理",
    "framework_read":"读取工作区或标志位","framework_work":"处理立绘槽位、预约或显示顺序的工作区数据",
    "gallery_registration":"登记鉴赏数据","logo_selection":"处理标志图选择","message":"显示对白并记录历史",
    "mission_command":"处理任务数据","music_info":"处理音乐信息","native_card_deck":"构建 Marie 对战牌组",
    "native_card_name":"将卡号转换为名称并写入输出缓冲","native_card_random":"从已获得卡片中抽取候选卡",
    "native_string_command":"处理原生字符串和缓冲区","object_priority":"处理对象优先级",
    "object_query":"查询图像对象并保留原生输出位置","object_rounding":"处理对象坐标取整",
    "perspective_default":"设置投影参数","quake_wrapper":"转发画面震动控制",
    "random_return":"返回随机数","random_work":"生成随机数并写入工作区",
    "registered_string":"输出已登记字符串","replay_end":"结束回想","script_entry_label":"记录或清空后续脚本入口名",
    "script_notice":"提交脚本通知","selection":"构造选择画面并回写结果","selection_policy":"设置选择行为",
    "system_language_mode":"查询语言模式","system_output":"向原生缓冲区输出系统信息",
    "time_zone":"切换时段","trial_links":"处理体验版链接","work_number_check":"检查本地工作区编号",
    "wait":"等待指定时长","wait_result":"等待并将结果写入指定索引",
    "wait_native_result":"等待并返回原生结果","wait_input":"等待输入",
    "card_check_to_script":"将卡片检查结果交给脚本","card_element_result":"比较卡片属性",
    "card_flag_get":"读取 GF2 卡片标志","card_flags":"读取 GF2 卡片标志",
    "card_flag_message":"显示获得卡片的消息","card_flag_set":"写入 GF2 卡片标志",
    "card_flag_set_all":"批量设置卡片标志","card_flag_to_script":"将卡片标志交给脚本",
    "card_selection_reset":"重置卡片选择状态","local_time":"处理本机时间",
    "story_background_control":"执行背景控制","story_background_draw":"绘制带场景参数的背景",
    "story_fixed_background_draw":"绘制固定背景","story_background_fade":"淡出背景",
    "story_background_motion":"执行背景运动","story_background_ripple":"处理背景波纹",
    "story_background_transform":"变换背景","story_bad_ending":"进入失败结局",
    "story_bustshot_change_wrapper":"切换立绘图像或表情","story_bustshot_draw":"绘制槽位立绘",
    "story_bustshot_fade_wrapper":"淡出立绘或对应的图像槽","story_bustshot_order":"调整立绘或精灵的绘制顺序",
    "story_bustshot_scale":"缩放立绘或精灵","story_bustshot_shift":"平移图像对象",
    "story_bustshot_wavering":"控制立绘摆动","story_camera_move":"移动摄像机",
    "story_card_presentation":"执行卡牌演出","story_card_select":"接入卡片选择流程",
    "story_character_draw":"按角色或框架槽位绘制对象","story_character_move":"按角色或框架槽位移动对象",
    "story_date_eyecatch":"显示日期过场","story_emotion":"执行角色情绪演出",
    "story_end":"结束剧情","story_fade_scene_wrapper":"转发场景淡出并清理本地状态",
    "story_film":"控制画面叠色层","story_flash":"执行闪屏",
    "story_framework_sprite_draw":"按框架参数绘制精灵","story_history_message":"处理历史消息",
    "story_history_suppression":"控制历史记录抑制","story_message_alias":"设置消息别名",
    "story_message_design":"设置消息框样式","story_message_mode":"切换消息显示方式",
    "story_message_newline":"处理消息换行","story_message_ruby":"处理文字注音",
    "story_mission_macro":"执行任务演出宏","story_movie":"播放影片","story_particle_clear":"清理粒子",
    "story_planned_control":"提交预定的图像控制","story_scene_change":"切换场景",
    "story_scene_command":"执行原生场景控制","story_scene_initialize":"初始化场景",
    "story_scene_name":"更新场景名称","story_sprite_animation":"控制精灵动画",
    "story_sprite_draw":"绘制精灵","story_sprite_fade":"淡出精灵","story_sprite_fade_wrapper":"转发精灵淡出",
    "story_sprite_filter_draw":"绘制带滤镜精灵","story_sprite_filter_fade":"淡出带滤镜精灵",
    "story_sprite_move":"移动精灵","story_sprite_movie":"播放精灵影片","story_sprite_scroll":"滚动精灵",
    "story_sprite_sequence":"播放精灵序列","story_submessage":"处理附加消息",
    "story_system_command":"修改剧情系统状态","story_system_query":"查询剧情系统状态",
    "story_tick":"读取计时值","story_timeline":"控制剧情时间线","story_window_hide":"隐藏消息窗口",
    "story_window_show":"显示消息窗口","story_work_query":"读取剧情工作区",
    "random_range":"在给定上限内取随机数，非正上限返回 0",
}
for prefix, bank in (("local","本地"),("global","全局")):
    for suffix, action in (("flags","标志"),("work","工作值"),("work_add","工作值相加"),("work_sub","工作值相减")):
        MOKA_OPS[prefix+"_"+suffix] = "写入"+bank+action
for channel, audio in (("bgm","背景音乐"),("se","音效"),("sse","连续音效"),
                       ("sv","SV 音轨"),("bgv","背景语音"),("voice","语音")):
    for verb, action in (("play","播放"),("play_once","按指定次数播放"),("play_pair","分前奏和主体播放"),
                          ("play_explicit","指定槽位播放"),("stop","停止"),("stop_400","按 400 毫秒停止"),
                          ("fade","淡出"),("volume","调整音量"),("wait","等待播放结束"),("sequence","排队播放")):
        MOKA_OPS[channel+"_"+verb] = action+" · "+audio
        MOKA_OPS[channel+"_"+verb+"_wrapper"] = "转发"+action+" · "+audio


def moka_labels(index,paths,contracts):
    """Collect callable library labels. Local address labels are not exports."""
    labels = defaultdict(list)
    pattern = re.compile(r"^label (moka_story__(\w+))(?:\((.*)\))?:$")
    total = plain = 0
    for path in paths:
        lines = index.read(path).splitlines()
        markers = []
        for ln,l in enumerate(lines):
            m = pattern.fullmatch(l)
            if not m:
                continue
            if m[3] is None:
                # Six no-argument exports in the present two library modules.
                # Labels representing another block in a function stay private.
                if not m[2].startswith(("cardselect__","product__","yuzuriha__","framework__")):
                    continue
                if re.search(r"_(?:L[\da-fA-F]+|_bb\d+)$",m[2]):
                    continue
                plain+=1
            markers.append((ln,m))
        for j,(ln,m) in enumerate(markers):
            total+=1
            stop = markers[j+1][0] if j+1<len(markers) else len(lines)
            body = "\n".join(lines[ln+1:stop])
            module,_,short = m[2].partition("__")
            params = ast.parse("def f("+(m[3] or "")+"): pass").body[0].args
            args = [x.arg for x in params.args if re.fullmatch(r"arg\d+",x.arg)]
            require(args==["arg"+str(i) for i in range(len(args))],m[1])
            ref = index.ref(path,ln+1)
            if "SEPALATER" in m[2]:
                require("raise BgiError(" in body,ref)
                index.record(new_item("separator",m[2],ref,status="框架分隔标签"))
                continue
            require(short or module.startswith("setupfor"),m[1])
            name = short or module
            if body.strip()=="return":
                require(name not in contracts,ref)
                item = new_item("empty",name,ref,arity=len(args),status="空标签，仅返回")
                item["aliases"] = [module+"."+name,m[1]]
                index.record(item)
                continue
            if name in contracts:
                require(len(args)==len(contracts[name][1]),f"{ref} 标签和合同参数不一致")
            if module=="framework":
                require(f"moka_dispatch_framework('framework{name}'," in body and name in contracts,ref)
            labels[name].append((module,m[1],ref,args,body))
    index.metrics.update(parameterized_labels=total-plain,plain_labels=plain,framework_wrappers=sum(
        mod=="framework" for group in labels.values() for mod,*_ in group))
    return labels


def moka_calls(index,paths,contracts,labels,expr):
    names = {full:name for name,rows in labels.items() for _,full,*_ in rows}
    statement = re.compile(r"^bgi\s+([\w:]+)\s*(.*)$")
    label = re.compile(r"^call (moka_story__\w+)(?:\((.*)\))?(?: from .*)?$")
    direct = re.compile(r"\b(moka_dispatch|moka_dispatch_date_bitmap|moka_execute_\w+)\(['\"](\w+)['\"]\s*,")
    totals = Counter()
    basis = defaultdict(Counter)
    for path in paths:
        for ln,line in enumerate(index.read(path).splitlines(),1):
            s = line.strip()
            def see(name,n,kind):
                index.see(name,n,index.ref(path,ln))
                totals[kind]+=1
                basis[name][kind]+=1
            if m:=statement.fullmatch(s):
                name = m[1]
                values = ast.parse(m[2] or "[]",mode="eval").body
                require(name in contracts and isinstance(values,ast.List)
                        and not any(isinstance(x,ast.Starred) for x in values.elts),index.ref(path,ln))
                see(name,len(values.elts),"bgi")
                if "(" in m[2]:
                    for call in ast.walk(values):
                        if isinstance(call,ast.Call) and direct_name(call.func) in expr:
                            args = call.args
                            require(not args or len(args)==1 and isinstance(args[0],ast.List),index.ref(path,ln))
                            see(direct_name(call.func),len(args[0].elts) if args else 0,"内嵌表达式")
            elif (m:=label.fullmatch(s)) and m[1] in names:
                call = ast.parse("f("+(m[2] or "")+")",mode="eval").body
                require(not call.keywords and not any(isinstance(a,ast.Starred) for a in call.args),s[:60])
                see(names[m[1]],len(call.args),"库标签 call")
            elif s.startswith("$ ") and (m:=direct.search(s)) and m[2] in contracts:
                # Only literal names with explicit argument tuples, never infer
                # call counts for indirect dispatch or for a Framework trampoline.
                try:
                    code = ast.parse(s[2:])
                except SyntaxError:
                    continue
                for call in ast.walk(code):
                    if not isinstance(call,ast.Call) or direct_name(call.func)!=m[1] or len(call.args)<2:
                        continue
                    if not isinstance(call.args[0],ast.Constant) or call.args[0].value!=m[2]:
                        continue
                    if m[1]=="moka_execute_system_query":
                        # Its second Python argument holds (filename, line).
                        require(len(call.args)==2,index.ref(path,ln))
                        see(m[2],0,"具名执行器")
                        continue
                    args = next((kw.value for kw in call.keywords if kw.arg=="arguments"),call.args[1])
                    if isinstance(args,(ast.Tuple,ast.List)) and not any(isinstance(x,ast.Starred) for x in args.elts):
                        see(m[2],len(args.elts),"具名执行器")
    index.metrics.update(story_files=len(paths),sources_by_type=dict(totals),
                         bgi_names=sum("bgi" in v for v in basis.values()))
    return basis


def moka_flow(index,paths):
    converter = index.root/"tools/convert_scripts.py"
    ir = index.root/"tools/story_ir.py"
    install = index.root/"tools/local_story.py"
    graph = "".join(p.name+":"+digest(p.read_bytes().replace(
        b"moka_local_story_main",b"moka_story__main"))+"\n" for p in paths)
    index.metrics["local_install_match"] = digest(graph.encode()) in index.read(install)
    require(index.metrics["local_install_match"],"本地剧情与安装清单不一致，核实生成来源")
    for key,mode,desc in (
            ("f_CallScript","call","解析唯一的静态脚本目标，生成可返回的 call。"),
            ("f_0f3","jump","解析唯一的静态脚本目标，生成不压入返回位置的 jump。"),
            ("f_0f7",None,"在 IR 中识别注册分派器，校验单参数名称或默认值 0，建立目标块索引。")):
        ref = line_at(index,converter,f'"{key}": "{mode}"') if mode else line_at(index,ir,'["callee"] == "f_0f7"')
        item = new_item("control",key,ref,arity=1,status="转换时解析脚本入口")
        item.update(effect=desc,signature="target_label" if mode else "registered_name_or_zero",
                    signature_basis="转换器输入",basis="生成后与普通控制流合并，未按指令归因",calls=None)
        if mode:
            item["evidence"].append(["静态转换",line_at(index,converter,"emitted = FLOW[name]")])
        item["evidence"].append(["注册目标解析",line_at(index,ir,'if statement.kind == "RegisteredScriptJumpStmt"')])
        item["trace"] = ["f_0f6"] if mode else ["f_CallScript","f_0f3"]
        index.record(item)
    index.items["handler/f_0f6"]["evidence"].append(["注册跳转",line_at(index,ir,'if values["register_callee"]')])


def moka(index):
    from bgi_moka_tables import Tables
    tables = Tables(index)
    registry = tables.env
    contracts = registry["CONTRACTS"]
    gaps = registry["COMMAND_GAPS"]
    fns = functions(index)
    paths = index.file_set(index.p["calls"])
    labels = moka_labels(index,paths,contracts)
    expr = {k:(table,op) for table in ("EXPRESSION_CONTRACTS","RANGE_EXPRESSION_CONTRACTS","QUERY_CONTRACTS")
            for k,op in registry[table].items()}
    basis = moka_calls(index,paths,contracts,labels,expr)
    ops = set(val[0] for val in contracts.values())
    dispatch,fn = fns["moka_dispatch"]
    alternatives = defaultdict(list)
    routes = branches(fn,"operation",ops,alternatives)
    audio,afn = fns["moka_audio_dispatch"]
    audio_routes = branches(afn,"operation",ops,alternatives)
    require(ops-routes.keys()==SPECIAL.keys(),f"需核对独立入口 {ops ^ (routes.keys()|SPECIAL.keys())}")
    statement = line_at(index,index.game/"00_bgi_statement.rpy","renpy.store.moka_dispatch(")
    label_dispatch = index.ref(dispatch,fns["moka_dispatch_framework"][1].lineno)
    index.metrics.update(contracts=len(contracts),operations=len(ops),contract_limits=len(gaps),
                         expression_names=len(expr),expression_only=len(expr.keys()-contracts.keys()),
                         label_only=len(labels.keys()-contracts.keys()))
    docs = {}
    for name in sorted(contracts.keys()|labels.keys()|expr.keys()):
        local = labels.get(name,[])
        if name in contracts:
            op,params,description = contracts[name]
            require(op in MOKA_OPS,op)
            kind = "function" if local else "handler"
            if op in SPECIAL:
                helper = SPECIAL[op]
                path,node = fns[helper]
                status = "专用执行入口"
            else:
                path,node = dispatch,routes[op]
                status = "按合同分派"
            item = new_item(kind,name,index.ref(path,node.lineno),arity=len(params),status=status)
            item.update(operation=op,signature=", ".join(params) or "()",signature_basis="合同参数类型",
                        contract_note=description,effect=MOKA_OPS[op]+"。")
            item["evidence"].append(["命令合同",tables.ref("CONTRACTS",name)])
            if "bgi" in basis[name]:
                item["evidence"].append(["语句入口",statement])
            if op in SPECIAL:
                item["trace"].append(SPECIAL[op])
                item["warning"] = "需走专用执行器，不能由通用语句分派代替。"
            elif op.startswith(("bgm_","sse_","sv_","bgv_","se_","voice_")):
                sub = audio_routes[op]
                item["evidence"].append(["语句分派",item["source"]])
                item["source"] = index.ref(audio,sub.lineno)
                path = audio
                targets(index,item,fns,sub.body)
            else:
                targets(index,item,fns,node.body)
            for other in alternatives.get(op,[]):
                item["evidence"].append(["同操作的其他条件",index.ref(path,other.lineno)])
            if op=="disabled_debug":
                item.update(kind="empty",status="本作关闭的调试入口")
                item["evidence"].append(["常量守卫",line_at(index,tables.base/"debug_commands.py","if ORIGINAL_DEBUG_LEVEL")])
            if op=="framework_forward":
                if name=="_EnlargeBGP":
                    target = "_EnlargeBG"
                    item["evidence"].append(["重排",line_at(index,tables.path,"def enlarge_scheduled_args")])
                elif name in registry["FRAMEWORK_SCHEDULED"]:
                    target = registry["FRAMEWORK_SCHEDULED"][name]
                else:
                    target = registry["FRAMEWORK_PRIMITIVES"][name][0]
                item["trace"].insert(0,target)
                item["effect"] = "转发至 "+target+"，"+MOKA_OPS[contracts[target][0]]+"。"
            if name in gaps:
                item["constraints"] = " ".join(gaps[name])
                item["evidence"].append(["适用边界",tables.ref("COMMAND_GAPS",name)])
                item["warning"] = item.get("warning","")+"工程另有适用条件或未覆盖分支，详见展开的工程记录。"
            for rel in distinct(re.findall(r"docs/[A-Za-z0-9_./-]+\.md",description)):
                path = index.root/rel
                if not path.is_file():
                    continue
                if rel not in docs:
                    docs[rel] = index.read(path).splitlines()
                line = next((i for i,l in enumerate(docs[rel],1) if name in l),1)
                item["evidence"].append(["工程说明",index.ref(path,line)])
        elif name in expr:
            table,op = expr[name]
            item = new_item("handler",name,tables.ref(table,name),arity=1,status="表达式读取")
            item.update(operation=op,effect="读取 "+op+"。" if table=="EXPRESSION_CONTRACTS" else MOKA_OPS[op]+"。",
                        signature="index" if table=="EXPRESSION_CONTRACTS" else "limit")
        else:
            module,full,ref,args,body = local[0]
            require(len(local)==1,name)
            item = new_item("control" if module.startswith("setupfor") else "function",
                            name,ref,arity=len(args),status="转换后的库标签")
            item.update(signature=", ".join(args) or "()",signature_basis="标签入参，已排除局部变量")
        if name in expr:
            table,op = expr[name]
            kind = {"QUERY_CONTRACTS":"query","EXPRESSION_CONTRACTS":"read","RANGE_EXPRESSION_CONTRACTS":"random"}[table]
            item["evidence"].extend([["表达式合同",tables.ref(table,name)],
                                     ["读取分支",line_at(index,tables.path,'if kind == "'+kind+'":')]])
            item["tags"].extend(["表达式",op])
        for module,full,ref,args,body in local:
            item["aliases"].extend(([module+"."+name] if name!=module else [])+[full])
            if name in contracts:
                item["evidence"].append([module+" 库标签",ref])
            if module=="framework":
                item["evidence"].append(["框架转发",label_dispatch])
            elif name not in contracts:
                literal = re.findall(r"(?:moka_dispatch|moka_execute_\w+)\(['\"](\w+)",body)
                literal += re.findall(r"^\s*bgi\s+(\w+)\s+\[",body,re.M)
                literal += re.findall(r"^\s*call (moka_story__\w+)",body,re.M)
                helpers = re.findall(r"\b(\w+)\(",body)
                skip = {"int32","int","str","len","range","library_scalar","moka_library_expression","BgiError"}
                item["trace"] = distinct(literal+[h for h in helpers if h not in skip and not h.startswith("_moka_")])[:14]
                for helper in item["trace"]:
                    if helper in fns:
                        p,h = fns[helper]
                        item["evidence"].append([helper,index.ref(p,h.lineno)])
        item["aliases"].extend(aliases(name))
        item["basis"] = "、".join(k+" × "+str(c) for k,c in basis[name].items()) or "可静态定位的直接调用"
        index.apply_calls(item,name)
        require(not item["observed"] or {item["arity"]}==set(index.seen[name]),f"{name} {item['arity']} {item['observed']}")
        index.record(item)
    moka_flow(index,paths)
