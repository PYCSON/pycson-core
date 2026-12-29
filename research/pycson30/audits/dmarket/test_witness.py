import unittest
import witness as w


class BlindBook(unittest.TestCase):
    def test_independent_count(self):
        result=w.audit()
        # min exactly k means all >= k but not all >= k+1.
        self.assertEqual(result['vectors_by_weakest_product'],
                         {str(k):(6-k)**4-(5-k)**4 for k in range(6)})
        self.assertEqual(result['possible_joint_depth_vectors'],1296)
        self.assertIsNone(result['net_ev'])

    def test_one_failing_output(self):
        for i in range(4):
            k=tuple(4 if i==j else 5 for j in range(4))
            self.assertEqual(w.check_case(k),(k,k))

    def test_same_people_different_orders(self):
        self.assertEqual(w.check_case((0,)*4,True),((5,)*4,(0,)*4))

    def test_observable_does_not_hide_price_or_quantity_or_terms(self):
        for index,value in ((3,1),(4,2),(5,(.2,.25)),(6,True)):
            book=w.frame(0,(5,)*4)
            before=w.visible(book)
            book[0][index]=value
            self.assertNotEqual(w.visible(book),before)

    def test_rebinding_an_existing_order_is_not_turnover(self):
        a=w.frame(0,(0,)*4)
        b=w.frame(1,(0,)*4)
        b[0][1]=a[0][1]
        with self.assertRaisesRegex(w.scan.Skip,'order_binding_conflict'):
            w.scan.match(a,b)
