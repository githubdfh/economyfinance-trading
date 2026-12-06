# 修复Excel文件中缺少表头的原文链接列

# 检查是否安装了必要的SQLite模块
if (-not (Get-Command -Name Import-Excel -ErrorAction SilentlyContinue)) {
    Write-Host "正在安装ImportExcel模块..."
    Install-Module -Name ImportExcel -Force -Scope CurrentUser
}

Import-Module ImportExcel

# 处理目录中的所有Excel文件
Get-ChildItem "数据" -Filter *.xlsx | Where-Object { $_.Name -notmatch '^~\$' } | ForEach-Object {
    $filePath = $_.FullName
    Write-Host "处理文件: $filePath"
    
    try {
        # 读取Excel文件
        $data = Import-Excel -Path $filePath
        
        # 检查文件是否为空
        if (-not $data) {
            Write-Host "文件为空，跳过" -ForegroundColor Yellow
            return
        }
        
        # 检查是否存在正确的表头
        $hasCorrectHeader = $data[0].PSObject.Properties.Name -contains '原文链接'
        
        # 识别URL列但表头错误或无表头的列
        $columnsToRemove = @()
        foreach ($column in $data[0].PSObject.Properties.Name) {
            if ($column -ne '原文链接') {
                $firstValue = $data[0].$column
                # 检查值是否是URL
                if ($firstValue -like '*http*' -or $firstValue -like '*://*') {
                    $columnsToRemove += $column
                }
            }
        }
        
        # 如果找到需删除的列且没有正确的表头时删除
        if ($columnsToRemove.Count -gt 0 -and !$hasCorrectHeader) {
            Write-Host "检测到 ${($columnsToRemove.Count)} 个重复列: ${($columnsToRemove -join ', ')}" -ForegroundColor Cyan
            
            # 创建新对象数组，排除这些列
            $newData = @()
            foreach ($row in $data) {
                $newRow = @{}
                foreach ($prop in $row.PSObject.Properties) {
                    if ($prop.Name -notin $columnsToRemove) {
                        $newRow[$prop.Name] = $prop.Value
                    }
                }
                $newData += [PSCustomObject]$newRow
            }
            
            # 导出修改后的Excel文件
            $newData | Export-Excel -Path $filePath -FreezeTopRow -AutoSize
            Write-Host "已成功移除重复列并更新文件" -ForegroundColor Green
        } else {
            Write-Host "未检测到需要移除的重复列" -ForegroundColor Green
        }
    }
    catch {
        Write-Host "处理文件时出错: $_" -ForegroundColor Red
    }
}