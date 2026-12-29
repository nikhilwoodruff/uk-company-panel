export const label = f => f[0].toUpperCase()+f.slice(1).replaceAll('_',' ')

// Keep the register spelling in the source data and on hover.
export function sentence(text){
  if(!text)return ''
  return text.toLowerCase()
    .replace(/\p{L}/u,c=>c.toUpperCase())
    .replace(/\b(uk|usa|eu|plc|llp|cic|nhs|bbc|bt|ibm|itv|hsbc|bmw|rbs|vat)\b/gi,s=>s.toUpperCase())
}
