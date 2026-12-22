// Entry of the PDF-chat phone bench: a separate app (own bundle id), never part of iBeto. scripts/phone_pdf_bench.sh
import {AppRegistry} from 'react-native';
import {PdfBench} from './PdfBench';

AppRegistry.registerComponent('IBeto', () => PdfBench);
