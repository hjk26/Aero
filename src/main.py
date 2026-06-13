# src/main.py
import os
import sys
import re
import subprocess
import argparse
import urllib.request
import zipfile
import io

GLOBAL_AERO_PATH = os.path.join(os.environ.get("USERPROFILE", "C:\\"), "Aero", "packages")

# ==========================================
# 1. THE LEXER (Grammar Scanner)
# ==========================================
class Token:
    def __init__(self, type_, value, line):
        self.type = type_
        self.value = value
        self.line = line
    def __repr__(self): return f"Token({self.type}, {repr(self.value)}, Line {self.line})"

class AeroLexer:
    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.line = 1
        
        self.rules = [
            ('COMMENT',   r'#.*'),
            ('GAME_TITLE',r'game\.title\b'),
            ('LOOP',      r'engine\.loop\b'),
            ('BLUEPRINT', r'blueprint\b'),
            ('LAYOUT',    r'layout\b'),
            ('PROPERTY',  r'property\b'),
            ('ROUTINE',   r'routine\b'),
            ('ON_CREATE', r'on_create\b'),
            ('ON_DESTROY',r'on_destroy\b'),
            ('INHERITS',  r'inherits\b'),
            ('SHARED',    r'shared\b'),
            ('HIDDEN',    r'hidden\b'),
            ('IMPORT',    r'import\b'),       
            ('FROM',      r'from\b'),
            ('AT',        r'at\b'),
            ('IF',        r'if\b'),
            ('ELSE',      r'else\b'),
            ('REF',       r'ref\b'),
            
            # ABSTRACT SYSTEM KEYWORDS
            ('CANVAS_CLEAR', r'canvas\.clear\b'),
            ('UI_PANEL',     r'ui\.panel\b'),
            ('UI_BUTTON',    r'ui\.button\b'),
            
            ('NUMBER',    r'-?\d+(\.\d+)?'),
            ('STRING',    r'".*?"'),
            ('IDENTIFIER',r'[a-zA-Z_]\w*'), 
            ('EQUALS',    r'=='),
            ('LEQ',       r'<='),
            ('GEQ',       r'>='),
            ('ASSIGN',    r'='),
            ('LPAREN',    r'\('),
            ('RPAREN',    r'\)'),
            ('COLON',     r':'),
            ('COMMA',     r','),
            ('DOT',       r'\.'),
            ('PLUS',      r'\+'),
            ('MINUS',     r'-'),
            ('INDENT',    r'\n[ \t]+'),
            ('NEWLINE',   r'\n'),
            ('WS',        r'[ \t]+'),
        ]
        
    def tokenize(self):
        tokens = []
        while self.pos < len(self.text):
            match_found = False
            for token_type, regex in self.rules:
                match = re.compile(regex).match(self.text, self.pos)
                if match:
                    val = match.group(0)
                    self.pos = match.end()
                    
                    if token_type == 'NEWLINE':
                        self.line += 1
                        tokens.append(Token('NEWLINE', '\n', self.line))
                    elif token_type == 'INDENT':
                        self.line += 1
                        tokens.append(Token('INDENT', val, self.line))
                    elif token_type in ('COMMENT', 'WS'):
                        pass  
                    else:
                        tokens.append(Token(token_type, val, self.line))
                    match_found = True
                    break
            if not match_found:
                print(f"Aero Lexer Error: Unknown syntax component at line {self.line}: '{self.text[self.pos]}'")
                sys.exit(1)
        return tokens

# ==========================================
# 2. THE PARSER (Recursive Descent Engine)
# ==========================================
class ASTNode: pass
class ProgramNode(ASTNode):
    def __init__(self, statements): self.statements = statements
class GameTitleNode(ASTNode):
    def __init__(self, value): self.value = value
class ImportNode(ASTNode):
    def __init__(self, path): self.path = path
class PropertyNode(ASTNode):
    def __init__(self, name, value, visibility='shared', type_layout=None):
        self.name = name
        self.value = value
        self.visibility = visibility
        self.type_layout = type_layout
class RoutineNode(ASTNode):
    def __init__(self, name, params, body, visibility='shared'):
        self.name = name
        self.params = params
        self.body = body
        self.visibility = visibility
class BlueprintNode(ASTNode):
    def __init__(self, name, parent, body_nodes):
        self.name = name
        self.parent = parent
        self.body = body_nodes
class EngineLoopNode(ASTNode):
    def __init__(self, body): self.body = body
class AssignNode(ASTNode):
    def __init__(self, target, expr):
        self.target = target
        self.expr = expr
class CallNode(ASTNode):
    def __init__(self, obj, method, args):
        self.obj = obj
        self.method = method
        self.args = args

class CanvasClearNode(ASTNode):
    def __init__(self, color_val): self.color_val = color_val
class UiPanelNode(ASTNode):
    def __init__(self, x, y, w, h, text):
        self.x, self.y, self.w, self.h, self.text = x, y, w, h, text
class UiButtonNode(ASTNode):
    def __init__(self, x, y, w, h, text, action_block=None):
        self.x, self.y, self.w, self.h, self.text = x, y, w, h, text
        self.action_block = action_block if action_block else []

class AeroParser:
    def __init__(self, tokens):
        self.tokens = [t for t in tokens if t.type not in ('NEWLINE',)] 
        self.pos = 0

    def peek(self): return self.tokens[self.pos] if self.pos < len(self.tokens) else None
    def consume(self, expected_type=None):
        tok = self.peek()
        if not tok: return None
        if expected_type and tok.type != expected_type:
            print(f"Aero Parser Error: Expected structure token {expected_type} but got {tok.type} at line {tok.line}")
            sys.exit(1)
        self.pos += 1
        return tok

    def parse(self):
        statements = []
        while self.peek():
            tok = self.peek()
            if tok.type == 'GAME_TITLE':
                self.consume()
                self.consume('ASSIGN')
                val = self.consume('STRING').value
                statements.append(GameTitleNode(val))
            elif tok.type == 'IMPORT':
                self.consume()
                val = self.consume('STRING').value
                statements.append(ImportNode(val))
            elif tok.type == 'BLUEPRINT':
                statements.append(self.parse_blueprint())
            elif tok.type == 'LOOP':
                self.consume()
                self.consume('COLON')
                loop_body = self.parse_block()
                statements.append(EngineLoopNode(loop_body))
            elif tok.type in ('CANVAS_CLEAR', 'UI_PANEL', 'UI_BUTTON'):
                statements.append(self.parse_native_primitive())
            elif tok.type == 'IDENTIFIER':
                next_tok = self.tokens[self.pos + 1] if self.pos + 1 < len(self.tokens) else None
                if next_tok and next_tok.type == 'LPAREN':
                    target = "Global"
                    method = self.consume('IDENTIFIER').value
                    self.consume('LPAREN')
                    args = []
                    while self.peek() and self.peek().type != 'RPAREN':
                        args.append(self.consume().value)
                        if self.peek() and self.peek().type == 'COMMA': self.consume()
                    self.consume('RPAREN')
                    statements.append(CallNode(target, method, args))
                else:
                    statements.append(self.parse_standalone_call())
            else:
                self.consume()
        return ProgramNode(statements)

    def parse_standalone_call(self):
        target = self.consume('IDENTIFIER').value
        self.consume('DOT')
        method = self.consume('IDENTIFIER').value
        self.consume('LPAREN')
        args = []                                                                       
        while self.peek() and self.peek().type != 'RPAREN':
            args.append(self.consume().value)
            if self.peek() and self.peek().type == 'COMMA': self.consume()
        self.consume('RPAREN')
        return CallNode(target, method, args)

    def parse_native_primitive(self):
        tok = self.consume()
        self.consume('LPAREN')
        args = []
        while self.peek() and self.peek().type != 'RPAREN':
            args.append(self.consume().value)
            if self.peek() and self.peek().type == 'COMMA': self.consume()
        self.consume('RPAREN')
        
        if tok.type == 'CANVAS_CLEAR':
            return CanvasClearNode(args[0] if args else "30")
        elif tok.type == 'UI_PANEL':
            return UiPanelNode(args[0], args[1], args[2], args[3], args[4] if len(args) > 4 else '""')
        elif tok.type == 'UI_BUTTON':
            action_nodes = []
            if self.peek() and self.peek().type == 'COLON':
                self.consume('COLON')
                action_nodes = self.parse_block()
            return UiButtonNode(args[0], args[1], args[2], args[3], args[4] if len(args) > 4 else '""', action_nodes)

    def parse_blueprint(self):
        self.consume('BLUEPRINT')
        name = self.consume('IDENTIFIER').value
        parent = None
        if self.peek() and self.peek().type == 'INHERITS':
            self.consume()
            parent = self.consume('IDENTIFIER').value
        self.consume('COLON')
        body = self.parse_block()
        return BlueprintNode(name, parent, body)

    def parse_block(self):
        block_nodes = []
        while self.peek() and self.peek().type in ('INDENT', 'PROPERTY', 'ROUTINE', 'SHARED', 'HIDDEN', 'IDENTIFIER', 'CANVAS_CLEAR', 'UI_PANEL', 'UI_BUTTON'):
            if self.peek().type == 'INDENT': self.consume()
            
            if self.peek() and self.peek().type in ('CANVAS_CLEAR', 'UI_PANEL', 'UI_BUTTON'):
                block_nodes.append(self.parse_native_primitive())
                continue
                
            visibility = 'shared'
            if self.peek() and self.peek().type in ('SHARED', 'HIDDEN'):
                visibility = self.consume().type.lower()
                
            if self.peek() and self.peek().type == 'PROPERTY':
                self.consume()
                p_name = self.consume('IDENTIFIER').value
                type_layout = None
                if self.peek() and self.peek().type == 'FROM':
                    self.consume()
                    type_layout = self.consume('IDENTIFIER').value
                self.consume('ASSIGN')
                p_val = self.consume().value
                block_nodes.append(PropertyNode(p_name, p_val, visibility, type_layout))
            elif self.peek() and self.peek().type == 'ROUTINE':
                self.consume()
                r_name = self.consume('IDENTIFIER').value
                self.consume('LPAREN')
                params = []
                while self.peek() and self.peek().type != 'RPAREN': params.append(self.consume().value)
                self.consume('RPAREN')
                self.consume('COLON')
                r_body = self.parse_block()
                block_nodes.append(RoutineNode(r_name, params, r_body, visibility))
            elif self.peek() and self.peek().type == 'IDENTIFIER':
                t = self.consume().value
                if self.peek() and self.peek().type == 'DOT':
                    self.consume()
                    m = self.consume('IDENTIFIER').value
                    self.consume('LPAREN')
                    args = []
                    while self.peek() and self.peek().type != 'RPAREN': 
                        args.append(self.consume().value)
                        if self.peek() and self.peek().type == 'COMMA': self.consume()
                    self.consume('RPAREN')
                    block_nodes.append(CallNode(t, m, args))
                elif self.peek() and self.peek().type == 'ASSIGN':
                    self.consume()
                    expr = self.consume().value
                    block_nodes.append(AssignNode(t, expr))
        return block_nodes

# ==========================================
# 3. CODE GENERATOR (Synthesizing Platform Targets)
# ==========================================
class AeroCodeGen:
    def __init__(self, target_mode="desktop"):
        self.target_mode = target_mode
        if target_mode == "kernel":
            self.headers = [
                "// Aero Bare-Metal Kernel Mode Execution Layer",
                "extern \"C\" void kernel_main();"
            ]
        else:
            self.headers = ["#include <iostream>", "#include <string>", "#include <vector>", "#include <memory>", "#include <stdlib.h>"]
        
        self.classes = []
        self.main_body = []
        self.uses_graphics = False
        self.uses_gui = False

    def generate(self, ast_root) -> str:
        self.scan_dependencies(ast_root)

        if self.target_mode != "kernel":
            if self.uses_graphics: self.headers.append('#include "raylib.h"')
            if self.uses_gui:
                self.headers.extend(["#define TextToFloat atof", "#define RAYGUI_IMPLEMENTATION", '#include "raygui.h"'])

        for stmt in ast_root.statements:
            if isinstance(stmt, ImportNode) and self.target_mode != "kernel":
                cleaned_path = stmt.path.strip('"')
                if f'#include "{cleaned_path}"' not in self.headers:
                    self.headers.append(f'#include "{cleaned_path}"')
            elif isinstance(stmt, BlueprintNode):
                self.classes.append(self.build_cpp_class(stmt))
            elif isinstance(stmt, CallNode):
                self.main_body.append(f"    {self.format_call(stmt)}")
            elif isinstance(stmt, (CanvasClearNode, UiPanelNode, UiButtonNode)):
                self.main_body.append(f"    {self.format_primitive(stmt)}")
            elif isinstance(stmt, EngineLoopNode):
                if self.target_mode == "kernel":
                    self.main_body.append("    // --- Bare-Metal Framebuffer Kernel Loop Implementation ---")
                    self.main_body.append("    while(true) {")
                    for sub_node in stmt.body:
                        self.main_body.append(f"        {self.format_primitive(sub_node)}")
                    self.main_body.append("    }")
                else:
                    self.main_body.append("    // --- Aero Automatically Generated Engine Context Init ---")
                    self.main_body.append('    InitWindow(1280, 720, "Aero Engine Runtime Workspace");')
                    self.main_body.append("    SetTargetFPS(60);")
                    self.main_body.append("\n    while(!WindowShouldClose()) {")
                    self.main_body.append("        BeginDrawing();")
                    for sub_node in stmt.body:
                        self.main_body.append(f"            {self.format_primitive(sub_node)}")
                    self.main_body.append("        EndDrawing();")
                    self.main_body.append("    }")
                    self.main_body.append("    CloseWindow();")

        cpp_code = "\n".join(self.headers) + "\n\n" + "\n".join(self.classes) + "\n\n"
        if self.target_mode == "kernel":
            cpp_code += "extern \"C\" void kernel_main() {\n" + "\n".join(self.main_body) + "\n}"
        else:
            cpp_code += "int main() {\n" + "\n".join(self.main_body) + "\n    return 0;\n}"
        return cpp_code

    def scan_dependencies(self, node):
        if hasattr(node, 'statements'):
            for s in node.statements: self.scan_dependencies(s)
        if hasattr(node, 'body'):
            for b in node.body: self.scan_dependencies(b)
        if isinstance(node, CanvasClearNode): self.uses_graphics = True
        if isinstance(node, (UiPanelNode, UiButtonNode)): 
            self.uses_graphics = self.uses_gui = True

    def format_primitive(self, node):
        if self.target_mode == "kernel":
            if isinstance(node, CanvasClearNode):
                return "volatile char* vga = (volatile char*)0xB8000;\n    for(int i=0; i<80*25*2; i+=2) { vga[i] = ' '; vga[i+1] = 0x07; }"
            elif isinstance(node, (UiPanelNode, UiButtonNode)):
                clean_txt = node.text.strip('"')
                return f"volatile char* vga = (volatile char*)0xB8000;\n    const char* str = \"{clean_txt}\";\n    for(int i=0; str[i] != '\\0'; ++i) {{ vga[i*2] = str[i]; vga[i*2+1] = 0x0F; }}"
            return ""
        
        if isinstance(node, CanvasClearNode):
            v = node.color_val
            return f"ClearBackground(CLITERAL(Color){{{v}, {v}, {v}, 255}});" if v.isdigit() else f"ClearBackground({v});"
        elif isinstance(node, UiPanelNode):
            return f"GuiPanel(CLITERAL(Rectangle){{{node.x}.0f, {node.y}.0f, {node.w}.0f, {node.h}.0f}}, {node.text});"
        elif isinstance(node, UiButtonNode):
            # 👈 UPGRADE: Wraps actions dynamically inside a native Raygui click check conditional block
            btn_call = f"if (GuiButton(CLITERAL(Rectangle){{{node.x}.0f, {node.y}.0f, {node.w}.0f, {node.h}.0f}}, {node.text})) {{\n"
            for act in node.action_block:
                btn_call += f"            {self.format_primitive(act)}\n"
            btn_call += "        }"
            return btn_call
        elif isinstance(node, CallNode):
            return self.format_call(node)
        return ""

    def format_call(self, node):
        args_str = ", ".join(node.args)
        if node.obj in ("Global", "Core", "Raylib", "Raygui"): return f"{node.method}({args_str});"
        return f"{node.obj}.{node.method}({args_str});"

    def build_cpp_class(self, bp_node):
        parent_chunk = f" : public {bp_node.parent}" if bp_node.parent else ""
        class_code = f"class {bp_node.name}{parent_chunk} {{\n"
        public_members, private_members = [], []
        
        for item in bp_node.body:
            if isinstance(item, PropertyNode):
                val_str = str(item.value)
                if val_str.startswith('"') and val_str.endswith('"'):
                    cpp_prop = f"    std::string {item.name} = {val_str};" # 👈 UPGRADE: Dynamic type mapping for strings
                else:
                    if '.' not in val_str and val_str.isdigit(): val_str += ".0"
                    cpp_prop = f"    float {item.name} = {val_str}f;"
                public_members.append(cpp_prop) if item.visibility == 'shared' else private_members.append(cpp_prop)
            elif isinstance(item, RoutineNode):
                cpp_routine = f"    void {item.name}() {{\n"
                for nested in item.body:
                    cpp_routine += f"        {nested.target} = {nested.expr};\n" if isinstance(nested, AssignNode) else f"        {self.format_primitive(nested)}\n"
                cpp_routine += "    }"
                public_members.append(cpp_routine) if item.visibility == 'shared' else private_members.append(cpp_routine)
                
        if public_members: class_code += "public:\n" + "\n".join(public_members) + "\n"
        if private_members: class_code += "private:\n" + "\n".join(private_members) + "\n"
        return class_code + "};\n"

# ==========================================
# 4. LOW LEVEL COMPILER COUPLING
# ==========================================
class AeroEmbeddedCompiler:
    def compile_to_native(self, cpp_source: str, output_name: str, release_mode: bool = False, target_mode="desktop") -> bool:
        print(f"\n5. Invoking Low-Level Target Engine Compiler [{target_mode.upper()}]...")
        
        if target_mode == "kernel":
            output_bin = output_name + ".o"
            compile_cmd = [
                "g++", "-c", cpp_source, "-o", output_bin,
                "-ffreestanding", "-O2", "-Wall", "-Wextra", 
                "-fno-exceptions", "-fno-rtti", "-std=c++17"
            ]
        else:
            if sys.platform == "win32" and not output_name.endswith(".exe"): output_name += ".exe"
            opt_level = "-Os" if release_mode else "-O0"
            compile_cmd = ["g++", opt_level, "-std=c++17", cpp_source, "-o", output_name]
            if release_mode: compile_cmd.extend(["-s", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections"])
            if sys.platform == "win32": compile_cmd.extend(["-lraylib", "-lopengl32", "-lgdi32", "-lwinmm"])
            else: compile_cmd.extend(["-lraylib", "-lGL", "-lm", "-lpthread", "-ldl", "-lrt", "-lX11"])
            
        if os.path.exists(".aero_packages"): compile_cmd.extend(["-I.aero_packages", "-L.aero_packages"])
        if os.path.exists(GLOBAL_AERO_PATH): compile_cmd.extend([f"-I{GLOBAL_AERO_PATH}", f"-L{GLOBAL_AERO_PATH}"])
            
        try:
            subprocess.run(compile_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
            print(f"✅ Deployment Complete -> Target Binary Created: {output_bin if target_mode == 'kernel' else output_name}")
            return True
        except (FileNotFoundError, subprocess.CalledProcessError) as e:
            err_msg = e.stderr if hasattr(e, 'stderr') else str(e)
            print(f"\n❌ Aero Linker Error: Low-level toolchain execution failed!\n{err_msg}")
            return False

# ==========================================
# 5. HYBRID AERO PACKAGE MANAGER (APM)
# ==========================================
def run_apm(pkg_name, is_local=False):
    target_dir = ".aero_packages" if is_local else GLOBAL_AERO_PATH
    os.makedirs(target_dir, exist_ok=True)
    if pkg_name.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(pkg_name, headers={'User-Agent': 'AeroCompiler/1.0'})
            with urllib.request.urlopen(req) as response:
                payload = response.read()
                if pkg_name.endswith(".zip"):
                    with zipfile.ZipFile(io.BytesIO(payload)) as z: z.extractall(target_dir)
                else:
                    with open(os.path.join(target_dir, pkg_name.split("/")[-1]), "wb") as f: f.write(payload)
            print("✅ Success: Module downloaded."); sys.exit(0)
        except Exception as e: print(f"❌ APM Fetching Error: {e}"); sys.exit(1)

    if pkg_name in ("raylib", "raygui"):
        try:
            url = "https://github.com/raysan5/raylib/releases/download/5.0/raylib-5.0_win64_mingw-w64.zip" if pkg_name == "raylib" else "https://raw.githubusercontent.com/raysan5/raygui/master/src/raygui.h"
            req = urllib.request.Request(url, headers={'User-Agent': 'AeroCompiler/1.0'})
            with urllib.request.urlopen(req) as response:
                if pkg_name == "raylib":
                    with zipfile.ZipFile(io.BytesIO(response.read())) as z:
                        with open(os.path.join(target_dir, "raylib.h"), "wb") as f: f.write(z.read("raylib-5.0_win64_mingw-w64/include/raylib.h"))
                        with open(os.path.join(target_dir, "libraylib.a"), "wb") as f: f.write(z.read("raylib-5.0_win64_mingw-w64/lib/libraylib.a"))
                else:
                    with open(os.path.join(target_dir, "raygui.h"), "wb") as f: f.write(response.read())
            print(f"✅ Success: Module linkage completed for {pkg_name}.")
        except Exception as e: print(f"❌ APM Fatal: {e}")
    sys.exit(0)

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "install": run_apm(sys.argv[2], is_local=("--local" in sys.argv))

    parser = argparse.ArgumentParser(description="Aero Language Compiler v1.8")
    parser.add_argument("filename", nargs="?", help="The path to your .aero source file")
    parser.add_argument("-o", "--output", help="Specify custom binary name", default=None)
    parser.add_argument("--release", help="Compile with Os high optimization parameters", action="store_true")
    parser.add_argument("--run", help="Automatically execute the compiled binary after a successful build", action="store_true")
    parser.add_argument("--mode", help="Target system environment: desktop or kernel", default="desktop")

    args = parser.parse_args()
    if not args.filename: parser.print_help(); sys.exit(1)
    if not os.path.exists(args.filename): print(f"Error: File '{args.filename}' not found."); sys.exit(1)
        
    with open(args.filename, "r", errors="ignore") as f: source_code = f.read()
        
    print("--- Aero Compiler Core Active ---")
    tokens = AeroLexer(source_code).tokenize()
    ast = AeroParser(tokens).parse()
    cpp_output = AeroCodeGen(target_mode=args.mode).generate(ast)
    
    target_binary_name = args.output if args.output else os.path.splitext(os.path.basename(args.filename))[0]
    temp_cpp_path = f"{target_binary_name}_intermediate.cpp"
    with open(temp_cpp_path, "w") as f: f.write(cpp_output)
        
    success = AeroEmbeddedCompiler().compile_to_native(temp_cpp_path, target_binary_name, release_mode=args.release, target_mode=args.mode)
    if success and os.path.exists(temp_cpp_path): os.remove(temp_cpp_path)
        
    if success and args.run and args.mode == "desktop":
        binary_executable = f"./{target_binary_name}.exe" if sys.platform == "win32" else f"./{target_binary_name}"
        print(f"\n🚀 Launching Application Engine: '{binary_executable}'...\n--------------------------------------------------")
        try: subprocess.run([binary_executable], check=True)
        except Exception as e: print(f"\nAero Runtime Error: Failed to execute application thread: {e}")

        
#pyinstaller --clean --onefile --name=aero src/main.py