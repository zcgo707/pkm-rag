
import re



with open('web_server.py', 'r') as f:

    lines = f.readlines()



# 找到 files = { 和 }

start = None

end = None

for i, line in enumerate(lines):

    if 'files = {' in line:

        start = i

    if start is not None and line.strip() == '}' and i > start:

        end = i

        break



if not start or not end:

    print("❌ 找不到 files 块")

    exit(1)



# 分离字典条目和混入的变量定义

dict_lines = []

var_lines = []

for line in lines[start+1:end]:

    s = line.strip()

    if not s or s.startswith('#'):

        dict_lines.append(line)

    elif re.match(r'^"[a-z_]+\.html":\s+\w+_html', s):

        if not s.endswith(','):

            line = line.rstrip() + ',\n'

        dict_lines.append(line)

    elif '=' in s and ('_html' in s or 'CSS' in s or 'NAV' in s):

        var_lines.append(line)

    else:

        dict_lines.append(line)



if var_lines:

    print(f"✅ 发现 {len(var_lines)} 行变量定义混入字典内部，已自动移出")

    new_lines = lines[:start] + var_lines + ['\n'] + [lines[start]] + dict_lines + lines[end:]

    with open('web_server.py', 'w') as f:

        f.writelines(new_lines)

else:

    print("ℹ️ 没有发现变量定义混入，检查逗号...")

    with open('web_server.py', 'w') as f:

        f.writelines(lines)



import py_compile

py_compile.compile('web_server.py', doraise=True)

print("✅ 语法验证通过！")

