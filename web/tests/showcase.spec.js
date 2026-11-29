import {test,expect} from '@playwright/test'
import {scenarios} from '../src/showcase-data.js'
test('verified four-scenario journey, isolation, refresh and mobile',async({page},testInfo)=>{
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
  page.on('requestfailed',r=>errors.push(`request failed: ${r.url()}`))
  page.on('response',r=>{if(r.status()>=400)errors.push(`HTTP ${r.status()}: ${r.url()}`)})
  page.on('request',r=>{if(/\/api(?:\/|\?)|\/health|mqtt|iotda/i.test(r.url())||!['GET','HEAD'].includes(r.method()))errors.push(`Unexpected request: ${r.method()} ${r.url()}`)})
  page.on('websocket',s=>errors.push(`Unexpected websocket: ${s.url()}`))
  await page.setViewportSize({width:1440,height:1000})
  await page.goto('showcase.html')
  await expect(page.getByRole('heading',{level:1})).toContainText('看见用水情境')
  await expect(page.getByText('已验证仿真样本 · 非实时设备监控',{exact:true})).toBeVisible()
  for(const s of scenarios){
    await page.getByRole('button',{name:s.title,exact:false}).click()
    await expect(page.getByTestId('scenario-title')).toHaveText(s.title)
    await expect(page.locator('.source-line')).toContainText(s.trial.trial_id)
    if(s.id==='presence_stop')await expect(page.getByTestId('situation')).toHaveText('未知')
    await page.screenshot({path:testInfo.outputPath(`${s.id}-desktop.png`),fullPage:true})
  }
  await page.getByRole('button',{name:'独立水接触风险',exact:false}).click()
  const physical=await page.getByTestId('physical').textContent()
  await page.getByRole('button',{name:'模拟确认知晓',exact:true}).click()
  await expect(page.getByRole('button',{name:'已模拟确认',exact:true})).toBeDisabled()
  await expect(page.getByTestId('physical')).toHaveText(physical)
  await expect(page.getByText('仅本页模拟确认，未发送业务请求或通知。物理信号未改变。',{exact:true})).toBeVisible()
  await page.screenshot({path:testInfo.outputPath('acknowledged.png'),fullPage:true})
  await page.getByLabel('回放窗口').selectOption('2')
  await expect(page.getByRole('button',{name:'模拟确认知晓',exact:true})).toBeEnabled()
  await page.getByRole('button',{name:'有人正常用水',exact:false}).click()
  await expect(page.getByRole('button',{name:'模拟确认知晓',exact:true})).toBeDisabled()
  await page.getByLabel('评估分区').selectOption('train')
  await expect(page.locator('.metric-scope')).toContainText('共 17 项')
  await page.getByLabel('评估分区').selectOption('all')
  await expect(page.locator('.metric-scope')).toContainText('共 34 项')
  await page.reload()
  await expect(page.getByTestId('scenario-title')).toHaveText('有人正常用水')
  for(const width of [390,1440]){
    await page.setViewportSize({width,height:844})
    for(const s of scenarios){await page.getByRole('button',{name:s.title,exact:false}).click();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();if(width===390)await page.screenshot({path:testInfo.outputPath(`${s.id}-390.png`),fullPage:true})}
  }
  expect(errors).toEqual([])
})
