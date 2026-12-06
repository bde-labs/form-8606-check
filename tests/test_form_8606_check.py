from __future__ import annotations

import json
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import mock_open, patch

from form_8606_check.calculator import FOOTER, evaluate
from form_8606_check.schema import load
from form_8606_check.cli import main


def form(year=2020, line1=7000, line2=0, line4=0, line6=0, line7=0, line8=7000, stated=None, **extra):
    return dict(year=year, line1=line1, line2=line2, line4=line4, line6=line6, line7=line7, line8=line8, stated=stated or {}, **extra)


def run_forms(*forms, whole=False):
    with patch('builtins.open', mock_open(read_data=json.dumps({'forms': forms}))):
        return evaluate('input.json', load('input.json'), whole)


def cli(*args):
    return subprocess.run(['python3', '-B', '-m', 'form_8606_check', *args], capture_output=True, text=True)


class FormTests(unittest.TestCase):
    def test_case_a_classic_backdoor(self):
        result = run_forms(form(stated={'line10': '1.000'}))
        c = result['forms'][0]['computed']
        self.assertEqual([c[k] for k in ('line3','line5','line9','line10','line11','line14','line18')], ['7000.00','7000.00','7000.00','1.000','7000.00','0.00','0.00'])
        self.assertEqual(result['forms'][0]['errors'], 0)

    def test_case_b_existing_ira_balance(self):
        c = run_forms(form(line6=93000))['forms'][0]['computed']
        self.assertEqual([c[k] for k in ('line9','line10','line11','line14','line18')], ['100000.00','0.070','490.00','6510.00','6510.00'])

    def test_case_c_rounding_three_and_four_places(self):
        base = dict(line2=12345,line6=150000,line8=20000)
        result = run_forms(form(**base, stated={'line10':'0.114','line11':2280}))
        self.assertEqual(result['forms'][0]['ratio_sensitivity'], dict(line11_3dp='2280.00',line11_4dp='2276.00',line11_unrounded='2275.88',max_diff='4.12'))
        self.assertEqual(result['forms'][0]['errors'], 0)
        c = result['forms'][0]['computed']
        self.assertEqual([c[k] for k in ('line3','line5','line9','line10','line11','line14','line18')], ['19345.00','19345.00','170000.00','0.114','2280.00','17065.00','17720.00'])
        self.assertEqual(run_forms(form(**base, stated={'line10':'0.1138','line11':2276}))['forms'][0]['errors'], 0)
        self.assertEqual(run_forms(form(**base, stated={'line10':'0.114','line11':2276}))['forms'][0]['errors'], 1)

    def test_case_d_line4_and_ratio_diagnoses(self):
        base = dict(line4=2000,line6=93000)
        valid = run_forms(form(**base,stated={'line10':'0.050'}))['forms'][0]
        self.assertEqual(valid['errors'], 0)
        self.assertEqual([valid['computed'][k] for k in ('line5','line9','line10','line11','line14')], ['5000.00','100000.00','0.050','350.00','6650.00'])
        for ratio, text in [('0.070','numerator is line 3, should be line 5'),('0.054','denominator is line 6 only')]:
            self.assertIn(text, str(run_forms(form(**base,stated={'line10':ratio}))['findings']))
        r = run_forms(form(line4=8000))
        self.assertEqual(r['forms'][0]['computed']['line5'], '0.00')
        self.assertIn('line4 exceeds line1: expected at most 7000.00, stated 8000.00', str(r['findings']))
        r_prior = run_forms(form(line1=0, line2=10000, line4=5000, line6=0, line7=0, line8=10000))
        self.assertEqual(r_prior['forms'][0]['status'], 'error')
        self.assertEqual(r_prior['forms'][0]['errors'], 1)
        self.assertIn('line4 exceeds line1: expected at most 0.00, stated 5000.00', str(r_prior['findings']))
        self.assertEqual(run_forms(form(line1='100.40', line2=1000, line4='100.45', line8=100), whole=True)['forms'][0]['errors'], 0)
        r_whole = run_forms(form(line1='100.40', line2=1000, line4='100.50', line8=100), whole=True)
        self.assertEqual(r_whole['forms'][0]['errors'], 1)
        self.assertIn('line4 exceeds line1: expected at most 100, stated 101', str(r_whole['findings']))

    def test_case_e_distribution_and_conversion_warning(self):
        expected_warning = [('part2', 'both a taxable conversion and a taxable distribution; the 10% additional tax rules are outside this tool')]
        for stated in ({'line15c': 8500}, {}):
            r = run_forms(form(line1=0, line2=15000, line6=70000, line7=10000, line8=20000, stated=stated))
            self.assertEqual((r['forms'][0]['errors'], r['forms'][0]['warnings']), (0, 1))
            warning = [f for f in r['findings'] if f['severity'] == 'warning']
            self.assertEqual([(f['check_id'], f['message']) for f in warning], expected_warning)
            c = r['forms'][0]['computed']
            self.assertEqual([c[k] for k in ('line3','line9','line10','line11','line12','line13','line14','line15a','line15c','line16','line17','line18')], ['15000.00','100000.00','0.150','3000.00','1500.00','4500.00','10500.00','8500.00','8500.00','20000.00','3000.00','17000.00'])
        r_zero_ws = run_forms(form(line1=0, line2=15000, line6=70000, line7=10000, line8=20000, line15c_worksheet_line5=0))
        self.assertEqual((r_zero_ws['forms'][0]['errors'], r_zero_ws['forms'][0]['warnings']), (0, 0))
        r_whole_zero = run_forms(form(line1=0, line2=0, line6=0, line7='0.40', line8=100), whole=True)
        self.assertEqual((r_whole_zero['forms'][0]['errors'], r_whole_zero['forms'][0]['warnings']), (0, 0))

    def test_case_f_ratio_cap_and_uncapped_error(self):
        base = dict(line1=0,line2=50000,line6=35000,line7=5000,line8=0)
        r = run_forms(form(**base,stated={'line10':'1.000'}))
        self.assertEqual((r['forms'][0]['errors'], r['forms'][0]['computed']['line10']), (0, '1.000'))
        self.assertEqual((r['forms'][0]['computed']['line12'],r['forms'][0]['computed']['line14']), ('5000.00','45000.00'))
        self.assertIn('ratio not capped at 1.000', str(run_forms(form(**base,stated={'line10':'1.250'}))['findings']))

    def test_case_g_skip_rule_and_line9_zero_ratio(self):
        r = run_forms(form(line8=0))
        self.assertEqual(r['forms'][0]['computed']['line14'], '7000.00')
        self.assertFalse(r['findings'])
        r = run_forms(form(line8=0,stated={'line5':7000,'line10':'1.000'}))
        self.assertEqual(r['forms'][0]['errors'], 3)
        self.assertEqual([f['check_id'] for f in r['findings']], ['part1-arithmetic', 'part1-arithmetic', 'ratio'])
        self.assertIn('cannot divide by zero', str(r['findings']))

    def test_ratio_fewer_than_three_places_and_arbitrary_precision(self):
        for ratio in ('0.07','1.25'):
            r = run_forms(form(line6=93000,stated={'line10':ratio}))
            self.assertIn('at least 3 decimal places', str(r['findings']))
        self.assertIn('ratio not capped', str(run_forms(form(line6=93000,stated={'line10':'1.25'}))['findings']))
        r = run_forms(form(line6=93000,stated={'line10':'0.07000000000000000000000000000000000'}))
        self.assertEqual(r['forms'][0]['errors'], 0)
        for ratio in ('0.07' + '0' * 4398, '0.07' + '0' * 4397 + '1'):
            r = run_forms(form(line6=93000, stated={'line10': ratio}))
            self.assertEqual(r['forms'][0]['computed']['line10'], ratio if ratio.endswith('0') else '0.070')
            self.assertEqual(r['forms'][0]['errors'], 0 if ratio.endswith('0') else 1)
            stdout = io.StringIO()
            raw = json.dumps({'forms': [form(line6=93000, stated={'line10': ratio})]})
            with patch('builtins.open', mock_open(read_data=raw)), patch.object(sys, 'argv', ['form_8606_check', '--json', 'input']), redirect_stdout(stdout):
                code = main()
            self.assertEqual(code, 0 if ratio.endswith('0') else 1)
            self.assertEqual(json.loads(stdout.getvalue())['exit_code'], code)
        r = run_forms(form(line6=93000))
        self.assertEqual(r['forms'][0]['computed']['line11'], '490.00')
        self.assertTrue(any(f['check_id'] == 'ratio' and f['severity'] == 'info' for f in r['findings']))

    def test_line6_derivation_and_floor_clamp(self):
        for ira, rollover, repayment, expected in [(50000,0,10000,'40000.00'),(5000,0,10000,'0.00'),(93000,2000,0,'95000.00')]:
            f = form(); del f['line6']; f.update(ira_value_dec31=ira,outstanding_rollovers=rollover,repayments=repayment)
            self.assertEqual(run_forms(f)['forms'][0]['computed']['line6'], expected)
        self.assertEqual(run_forms(form(stated={'line4':1,'line6':1}))['forms'][0]['errors'], 2)

    def test_part1_line14_zero_clamp_and_part2_mismatch(self):
        r = run_forms(form(line1='0.01',line6=0,line7=1,line8=1,stated={'line16':2,'line17':2,'line18':3}))
        self.assertEqual(r['forms'][0]['computed']['line14'], '0.00')
        self.assertEqual(r['forms'][0]['computed']['line13'], '0.02')
        self.assertEqual(sum(f['check_id']=='part2' and f['severity']=='error' for f in r['findings']), 3)
        self.assertEqual(r['forms'][0]['warnings'], 1)

    def test_basis_chain_consecutive_worksheet_gap_and_prior_line14(self):
        prev = form(year=2024,line6=93000)
        curr = form(year=2025,line1=0,line2=6510,line8=0)
        self.assertEqual(run_forms(curr,prev)['forms'][1]['errors'], 0)
        curr['line2']=6500; curr['prior_line14']=6510
        self.assertEqual(run_forms(prev,curr)['forms'][1]['errors'], 1)
        curr['line2']=7010; curr['prior_line15c_worksheet_line6']=500
        self.assertEqual(run_forms(prev,curr)['forms'][1]['errors'], 0)
        self.assertIn('check the last Form 8606 filed', str(run_forms(form(year=2023),form(year=2025))['findings']))
        self.assertEqual(run_forms(form(year=2025,prior_line14=6000))['forms'][0]['errors'], 1)
        self.assertEqual(run_forms(form(year=2024,prior_line14=6000))['forms'][0]['errors'], 0)

    def test_whole_dollars_mode(self):
        r = run_forms(form(line2=12345,line6=150000,line8=20000,stated={'line11':'2280.40','line18':'17719.50'}),whole=True)
        self.assertEqual(r['forms'][0]['errors'], 0)
        self.assertEqual(r['forms'][0]['ratio_sensitivity']['max_diff'], '4.12')

    def test_json_output_schema(self):
        result = cli('--json','samples/valid.json')
        data = json.loads(result.stdout)
        self.assertEqual((result.returncode,data['exit_code'],data['footer']), (0,0,FOOTER))
        self.assertIsInstance(data['files'][0]['forms'][0]['computed']['line3'],str)
        self.assertFalse(data['whole_dollars'])
        self.assertEqual(set(data), {'whole_dollars', 'files', 'exit_code', 'footer'})
        file = data['files'][0]
        self.assertEqual(set(file), {'file', 'forms', 'findings'})
        self.assertEqual(file['file'], 'samples/valid.json')
        for item in file['forms']:
            self.assertEqual(set(item), {'year', 'skipped', 'status', 'errors', 'warnings', 'computed', 'ratio_sensitivity'})
            self.assertEqual(set(item['computed']), {'line3','line5','line6','line9','line10','line11','line12','line13','line14','line15a','line15c','line16','line17','line18'})
            self.assertTrue(all(isinstance(v, str) or v is None for v in item['computed'].values()))
            if item['skipped']:
                self.assertIsNone(item['ratio_sensitivity'])
                self.assertTrue(all(item['computed'][k] is None for k in ('line5','line6','line9','line10','line11','line12','line13')))
            else:
                self.assertEqual(set(item['ratio_sensitivity']), {'line11_3dp','line11_4dp','line11_unrounded','max_diff'})
                self.assertTrue(all(isinstance(v, str) for v in item['ratio_sensitivity'].values()))
        for finding in file['findings']:
            self.assertEqual(set(finding), {'file', 'year', 'check_id', 'severity', 'message'})

    def test_line15c_worksheet_line5_overrides_line15a(self):
        base = dict(line1=0, line2=15000, line6=70000, line7=10000, line8=20000)
        r = run_forms(form(**base, line15c_worksheet_line5='6000.00', stated={'line15a': 8500, 'line15c': 6000}))
        c = r['forms'][0]['computed']
        self.assertEqual((c['line15a'], c['line15c']), ('8500.00', '6000.00'))
        self.assertEqual(r['forms'][0]['errors'], 0)
        r = run_forms(form(**base, line15c_worksheet_line5=6000, stated={'line15c': 8500}))
        self.assertEqual([f['message'] for f in r['findings'] if f['severity'] == 'error'], ['line15c: expected 6000.00, stated 8500.00'])
        r = run_forms(form(**base, line15c_worksheet_line5=9000))
        self.assertEqual([f['message'] for f in r['findings'] if f['severity'] == 'error'], ['line15c_worksheet_line5 exceeds line15a: expected at most 8500.00, stated 9000.00'])
        r = run_forms(form(line7=0, line8=0, line15c_worksheet_line5=1))
        self.assertEqual([f['check_id'] for f in r['findings'] if f['severity'] == 'error'], ['part1-arithmetic'])
        self.assertEqual(run_forms(form(**base))['forms'][0]['computed']['line15c'], '8500.00')

    def test_very_large_year_serializes_in_text_and_json(self):
        big = '2' + '0' * 5000
        text = json.dumps({'forms': [form(year=0)]}).replace('"year": 0', '"year": ' + big)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'big.json')
            with open(path, 'w', encoding='utf-8') as stream:
                stream.write(text)
            plain = cli(path)
            self.assertEqual(plain.returncode, 0, plain.stderr)
            self.assertEqual(plain.stderr, '')
            self.assertIn(f'{path}:{big} summary: status=ok', plain.stdout)
            self.assertTrue(plain.stdout.rstrip().endswith(FOOTER))
            report = cli('--json', path)
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertEqual(report.stderr, '')
            data = json.loads(report.stdout, parse_int=str)
            self.assertEqual(data['files'][0]['forms'][0]['year'], big)
            self.assertEqual(data['exit_code'], '0')

    def test_schema_rejections_exit_2(self):
        base = form()
        invalid = ['{', '{"forms":[NaN]}', '[]', '{"forms":[]}', json.dumps({'forms':[{}]}), json.dumps({'forms':[base], 'extra':1})]
        for key,value in [('line1',-1),('line1','-1'),('line1',1.2),('line1',True),('line1','100\n'),('line1','10.123'),('year',True),('year',1999),('unknown',0),('stated',{'line10':0.1}),('stated',{'unknown':0})]:
            item = dict(base); item[key]=value; invalid.append(json.dumps({'forms':[item]}))
        missing = dict(base); del missing['line6']; invalid.append(json.dumps({'forms':[missing]}))
        invalid.append(json.dumps({'forms':[base,base]}))
        for raw in invalid:
            stdout, stderr = io.StringIO(), io.StringIO()
            with self.subTest(raw=raw), patch('builtins.open',mock_open(read_data=raw)), patch.object(sys, 'argv', ['form_8606_check', 'input']), redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(main(), 2)
            self.assertEqual(stdout.getvalue(), '')
            self.assertTrue(stderr.getvalue())

        digits = '9' * 4400
        for amount_json in ('"' + digits + '.50"', digits):
            raw = ('{"forms":[{"year":2020,"line1":' + amount_json +
                   ',"line2":0,"line4":0,"line6":0,"line7":0,"line8":0,"stated":{"line3":0}}]}')
            for flags in ([], ['--whole-dollars'], ['--json'], ['--json', '--whole-dollars']):
                stdout = io.StringIO()
                with self.subTest(amount=amount_json[:10], flags=flags), patch('builtins.open', mock_open(read_data=raw)), patch.object(sys, 'argv', ['form_8606_check', *flags, 'input']), redirect_stdout(stdout):
                    self.assertEqual(main(), 1)
                output = stdout.getvalue()
                expected = ('1' + '0' * 4400 if flags and '--whole-dollars' in flags and amount_json.startswith('"') else digits)
                self.assertIn(expected, output)
                if '--json' in flags:
                    self.assertEqual(json.loads(output)['exit_code'], 1)

    def test_cli_samples_flags_and_multifile_fail_fast(self):
        for args, code in [(('samples/valid.json',),0),(('samples/fail.json',),1),(('samples/invalid_json.json',),2),(('samples/invalid_negative.json',),2),(('samples/invalid_missing_key.json',),2),(('samples/valid.json','samples/invalid_json.json'),2),((),2),(('--unknown',),2),(('--jso',),2)]:
            r=cli(*args)
            self.assertEqual(r.returncode,code)
            if code == 2: self.assertEqual(r.stdout,'')


if __name__ == '__main__':
    unittest.main()
