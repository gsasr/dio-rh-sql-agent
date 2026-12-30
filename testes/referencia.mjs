// Uso opcional: node testes/referencia.mjs ../people-analytics-ai-copilot/site
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

if (!process.argv[2]) throw new Error('Indique o diretório site do Copilot.');
const base = resolve(process.argv[2]);
const { metrics, select } = await import(pathToFileURL(resolve(base, 'engine.mjs')));
const dados = JSON.parse(readFileSync(resolve(base, 'data.json'), 'utf8'));
const chaves = ['headcount','payroll','voluntary','involuntary','turnoverCost','departures','overtime'];
const emitir = campos => console.log(campos.join(','));
emitir(['inicio','fim','unidade', ...chaves]);
for (const ano of ['2024','2025']) {
  const periodos = [[ano+'-01',ano+'-12'],...dados.months.filter(m => m.startsWith(ano)).map(m=>[m,m])];
  for (const [from,to] of periodos) {
    for (const unit of ['Todas', ...dados.units]) {
      const valores = metrics(select(dados, {from,to,unit}));
      const colunas = chaves.map(k => ['voluntary','involuntary'].includes(k) ? 100*valores[k] : valores[k]);
      if (!colunas.every(Number.isFinite)) throw Error('Valor ausente ou inválido na referência');
      emitir([from,to,unit,...colunas]);
    }
  }
}
