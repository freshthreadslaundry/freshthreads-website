import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from time_savings import calculate_time_saved

def invoice(items, **kwargs):
    return dict(items=items, deliveryStatus=kwargs.get('deliveryStatus','Delivered'), cancelled=kwargs.get('cancelled',False), paymentStatus=kwargs.get('paymentStatus','Pending'))
def item(service, qty, unit): return dict(service=service, quantity=qty, unit=unit)

class TimeSavingsTests(unittest.TestCase):
    def test_real_labels_weight_and_combined_service_count_once(self):
        result=calculate_time_saved([invoice([item('Shirt Steam Iron',10,'item(s)'),item('Wash and Fold per KG (11 pcs)',2.5,'kg'),item('Wash and Steam Iron per KG (4.0 KG)',4,'kg')])])
        self.assertEqual(result['totalMinutes'],105)
        self.assertEqual(result['invoiceCount'],1)
        self.assertEqual([s['quantity'] for s in result['services']],[10,2.5,4,0])
    def test_cancelled_unfulfilled_and_unknown_services_excluded(self):
        results=calculate_time_saved([
            invoice([item('Steam iron',10,'items')],cancelled=True),
            invoice([item('Dry cleaning',2,'items'),item('Pant wash and iron',2,'items'),item('Stem Iron',3,'items')])])
        self.assertEqual(results['totalMinutes'],0)
        self.assertEqual(results['invoiceCount'],0)
    def test_payment_status_does_not_change_time_and_bad_quantities_skipped(self):
        valid=item('Only Steam Ironing',3,'items')
        a=calculate_time_saved([invoice([valid],paymentStatus='Paid')])
        b=calculate_time_saved([invoice([valid],paymentStatus='Pending')])
        self.assertEqual(a,b)
        bad=[item('Steam iron',q,'items') for q in [-1,0,None,'bad',float('nan'),float('inf'),1.5]]
        self.assertEqual(calculate_time_saved([invoice(bad)])['totalMinutes'],0)
    def test_shoe_time_and_booked_service_context(self):
        result=calculate_time_saved([invoice([item('Sports Shoe*',2,'item(s)')]), invoice([item('Steam iron',4,'items')],deliveryStatus='Not Delivered')])
        self.assertEqual(result['totalMinutes'],42)
        self.assertIn('steamIron',result['bookedServices'])
        self.assertNotIn('steamIron',result['completedServices'])
        self.assertIn('shoeCare',result['completedServices'])
    def test_invoiced_wash_fold_counts_before_delivery(self):
        result=calculate_time_saved([invoice([item('Wash and Fold per KG',4.7,'kg')],deliveryStatus='Not Delivered')])
        self.assertAlmostEqual(result['totalMinutes'],28.2)
        self.assertEqual(result['invoiceCount'],1)
    def test_no_history_and_demo_totals(self):
        self.assertEqual(calculate_time_saved([])['totalMinutes'],0)
        self.assertEqual(calculate_time_saved([invoice([item('Wash & iron',4,'kg')]),invoice([item('Steam ironing',20,'items')])])['totalMinutes'],120)
if __name__=='__main__':unittest.main()
