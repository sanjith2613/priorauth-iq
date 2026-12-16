<#
Create the two FREE Azure resources (Document Intelligence F0 + Azure AI Search Free, branded Foundry IQ) with the
Azure CLI and print the .env lines to paste. Needs: Azure CLI installed and `az login` done.

  powershell -ExecutionPolicy Bypass -File scripts\azure_setup.ps1 -Suffix sanjith01

Content Understanding is created in the portal (see docs/azure_setup.md) because it also needs
a model deployment in Microsoft Foundry. Delete everything later with:
  az group delete -n rg-priorauth --yes
#>
param(
    [Parameter(Mandatory = $true)][string]$Suffix,
    [string]$Location = "eastus",
    [string]$Group = "rg-priorauth"
)
$ErrorActionPreference = "Stop"
$di = "priorauth-docintel-$Suffix"
$search = "priorauth-search-$Suffix"

Write-Host "==> Resource group $Group in $Location" -ForegroundColor Cyan
az group create -n $Group -l $Location | Out-Null

Write-Host "==> Document Intelligence (F0 free tier): $di" -ForegroundColor Cyan
az cognitiveservices account create -n $di -g $Group -l $Location --kind FormRecognizer --sku F0 --custom-domain $di --yes | Out-Null

Write-Host "==> Azure AI Search (Free tier): $search" -ForegroundColor Cyan
az search service create -n $search -g $Group -l $Location --sku free | Out-Null

$diEndpoint = az cognitiveservices account show -n $di -g $Group --query properties.endpoint -o tsv
$diKey = az cognitiveservices account keys list -n $di -g $Group --query key1 -o tsv
$searchKey = az search admin-key show --service-name $search -g $Group --query primaryKey -o tsv

Write-Host "`nPaste these lines into .env:" -ForegroundColor Green
Write-Host "EXTRACT_PROVIDER=docintel"
Write-Host "DOCINTEL_ENDPOINT=$diEndpoint"
Write-Host "DOCINTEL_KEY=$diKey"
Write-Host "SEARCH_PROVIDER=azure"
Write-Host "SEARCH_ENDPOINT=https://$search.search.windows.net"
Write-Host "SEARCH_KEY=$searchKey"
