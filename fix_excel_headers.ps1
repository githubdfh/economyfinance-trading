# 修复Excel文件中的原文链接表头问题
# 安装必需模块
if (-not (Get-Module -ListAvailable -Name ImportExcel)) {
    Install-Module -Name ImportExcel -Force -Scope CurrentUser
}

# 导入模块
Import-Module ImportExcel

# 处理目录中的所有Excel文件
$excelFiles = Get-ChildItem "数据" -Filter *.xlsx | Where-Object { $_.Name -notmatch '^~\$' }

foreach ($file in $excelFiles) {
    $fullPath = $file.FullName
    
    # 读取Excel文件
    $data = Import-Excel -Path $fullPath
    
    # 检查是否存在'原文链接'列
    if ($data[0].PSObject.Properties.Name -contains '原文链接') {
        # 过滤掉'原文链接'列为空白或未定义的行
        $filteredData = $data | Where-Object { $_.'原文链接' -ne $null -and $_.'原文链接' -ne '' }
        
        # 保存修改后的Excel
        $filteredData | Export-Excel -Path $fullPath -FreezeTopRow -AutoSize
        Write-Host "已修复文件: $fullPath"
    } else {
        Write-Host "文件 $fullPath 没有'原文链接'列，跳过"
    }
}
