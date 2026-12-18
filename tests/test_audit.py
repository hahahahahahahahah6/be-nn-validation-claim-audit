import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from be_nn_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Belgian national number', 'Belgium national number', 'Belgian national registration number', 'Rijksregisternummer', 'numéro de registre national', 'numero de registre national', 'Belgian NISS', 'Belgian RRN'):
            self.assertEqual(claims('We validate ' + subject + '.'), (True, False))
            self.assertEqual(claims(subject + ' verification works.'), (True, False))
            self.assertEqual(claims('We do not check ' + subject + '.'), (False, True))
        self.assertEqual(claims('No checking Belgian national number; verify Belgian RRN.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate Belgian national number\n```\n~~~\ncheck Belgian RRN\n~~~')), (False, False))
        for name in ('NN', 'NISS', 'RRN'):
            self.assertEqual(claims('We validate ' + name + '.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.be.nn\nstdnum.be.nn.validate(x)', 'import stdnum.be.nn as p\np.is_valid(x)', 'from stdnum.be import nn as p\np.is_valid(x)', 'from stdnum.be.nn import validate as check\ncheck(x)', 'from custom import is_valid_be_nn\nis_valid_be_nn(x)', 'obj.check_be_nn(x)', 'verify_be_nn(x)', 'validate_belgian_national_number(x)', 'validate_belgium_national_number(x)', 'validate_rijksregisternummer(x)', 'validate_niss(x)', 'validate_rrn(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.be.nn import validate\nvalidate = other\nvalidate(x)', 'from stdnum.be import nn\nnn: object = other\nnn.validate(x)', 'from stdnum.be.nn import validate as validate_niss\nvalidate_niss = other\nvalidate_niss(x)', 'def validate(x): pass\nvalidate(x)', 'import stdnum.be.eid\nstdnum.be.eid.validate(x)', 'import stdnum.be.bis\nstdnum.be.bis.validate(x)', 'from stdnum.be.bis import validate as validate_niss\nvalidate_niss(x)', 'from stdnum.be.eid import validate as validate_rrn\nvalidate_rrn(x)', 'import stdnum.be.bis as p\np.check_be_nn(x)', 'from stdnum.be import eid as validate_niss\nvalidate_niss(x)', 'from stdnum.be import nn as p\np = other\np.check_be_nn(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Belgian national number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.be.nn import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'be_nn_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-be-nn-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Belgian national registration number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.be.nn import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-be-nn-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'be_nn_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'be_nn_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_nn(self):
        from stdnum.be import nn
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum, InvalidComponent
        for name in ('validate', 'is_valid', 'compact', 'format', 'get_birth_date', 'get_birth_year', 'get_birth_month', 'get_gender'):
            self.assertTrue(callable(getattr(nn, name)))
        for name in ('calc_check_digit', 'info', 'split', 'mask', 'checksum', 'get_type', 'get_legal_gender'):
            self.assertFalse(hasattr(nn, name))
        for value, expected in (('85.07.30-033 28', '85073003328'), ('85 07 30 033 28', '85073003328'), ('85073003328', '85073003328'), ('17 07 30 033 84', '17073003384'), ('85073003427', '85073003427'), (' 85073003328 ', '85073003328'), ('８５０７３００３３２８', '85073003328'), ('85000003306', '85000003306')):
            self.assertEqual(nn.validate(value), expected)
            self.assertTrue(nn.is_valid(value))
        for value, expected in (('85073003328', '85.07.30-033.28'), ('', '..-.'), ('abc', 'ab.c.-.')):
            self.assertEqual(nn.format(value), expected)
        self.assertEqual(nn.compact(' 85.07-30 033 28 '), '85073003328')
        self.assertEqual(nn.get_birth_date('85.07.30-033 28'), datetime.date(1985, 7, 30))
        self.assertEqual(nn.get_birth_year('85073003328'), 1985)
        self.assertEqual(nn.get_birth_month('85073003328'), 7)
        self.assertEqual(nn.get_gender('85073003328'), 'M')
        self.assertEqual(nn.get_gender('85073003427'), 'F')
        self.assertIsNone(nn.get_birth_date('85000003306'))
        self.assertEqual(nn.get_birth_year('85000003306'), 1985)
        self.assertIsNone(nn.get_birth_month('85000003306'))
        for exc, values in ((InvalidFormat, ('', 'abc', '8507300332A', '00000000000', '85/07/30/033/28')), (InvalidLength, ('8507300332', '850730033280')), (InvalidChecksum, ('12345678901',)), (InvalidComponent, ('85133003370',))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        nn.validate(value)
                    self.assertFalse(nn.is_valid(value))


if __name__ == '__main__':
    unittest.main()
