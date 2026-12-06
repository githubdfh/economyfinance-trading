# 修复Excel文件中重复的原文链接列（改进版本）
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false

# 处理目录中的Excel文件
Get-ChildItem "数据" -Filter *.xlsx | Where-Object { $_.Name -notmatch '^~\$' } | ForEach-Object {
    $filePath = $_.FullName
    Write-Host "处理文件: $filePath"
    
    # 检查文件是否已被修复
    if ($_.Name -match '_fixed') {
        Write-Host "跳过已修复文件"
        return
    }
    
    $workingCopy = "$($_.DirectoryName)\TEMPFILE.xlsx"
    
    try {
        # 创建临时副本
        Copy-Item -Path $filePath -Destination $workingCopy
        $workbook = $excel.Workbooks.Open($workingCopy)
        $worksheet = $workbook.Worksheets(1)
        
        # 获取所有列标题
        $headerRow = 1
        $maxCol = $worksheet.UsedRange.Columns.Count
        $headers = @()
        
        for ($col = 1; $col -le $maxCol; $col++) {
            $headers += $worksheet.Cells($headerRow, $col).Value
        }
        
        # 查找正确的原文链接列
        $validLinkColumn = $null
        $dupColumnsToDelete = @()
        
        # 先查找正确命名的列
        for ($col = 0; $col -lt $headers.Count; $col++) {
            if ($headers[$col] -eq '原文链接') {
                $validLinkColumn = $col + 1
                break
            }
        }
        
        # 如果没有找到正确命名的列，查找URL列
        if (-not $validLinkColumn) {
            for ($col = 0; $col -lt $headers.Count; $col++) {
                $val = $worksheet.Cells($headerRow + 1, $col + 1).Value
                if ($val -like '*http*' -or $val -like '*://*') {
                    $dupColumnsToDelete += $col + 1
                }
            }
        }
        
        # 删除重复列（如果有）
        if ($dupColumnsToDelete.Count -gt 0) {
            $dupColumnsToDelete = $dupColumnsToDelete | Sort-Object -Descending
            foreach ($col in $dupColumnsToDelete) {
                Write-Host "删除重复列: 列$col"
                $columns = ($worksheet.Columns).Item($col)
                [void]$columns.Delete()
            }
        }
        
        # 保存更改并清除COM引用
        $workbook.Save()
        $workbook.Close($false)
        $workbook = $null
        
        # 替换原始文件
        Move-Item -Path $workingCopy -Destination $filePath -Force
        Write-Host "修复完成: $filePath"
    }
    catch {
        Write-Host "处理文件时出错: $_" -ForegroundColor Red
        if (Test-Path $workingCopy) {
            Remove-Item -Path $workingCopy -Force
        }
    }
    finally {
        if ($workbook) {
            $workbook.Close($false)
        }
    }
}

# 退出Excel
$excel.Quit()
[System.Runtime.Interopservices.Marshal]::ReleaseComObject($excel) | Out-Null
[System.GC]::Collect()
[System.GC]::WaitForPendingFinalizers()