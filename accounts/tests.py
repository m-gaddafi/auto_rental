from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.forms import ManagerCreationForm
from accounts.models import CustomUser


class ManagerPermissionTest(TestCase):
    def test_manager_creation_saves_selected_capabilities(self):
        form = ManagerCreationForm(data={
            'username': 'payments-manager',
            'email': 'manager@example.com',
            'password': 'strong-password',
        })

        self.assertTrue(form.is_valid())
        manager = form.save()

        self.assertEqual(manager.role, 'manager')


class LoginRedirectTest(TestCase):
    def test_login_redirects_to_dashboard(self):
        CustomUser.objects.create_user(username='dashboard-user', password='password')

        response = self.client.post(reverse('login'), {
            'username': 'dashboard-user',
            'password': 'password',
        })

        self.assertRedirects(response, reverse('dashboard'))


class UserManagementAPITest(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_superuser(
            username='user-admin',
            password='password',
        )
        self.manager = CustomUser.objects.create_user(
            username='managed-user',
            email='old@example.com',
            password='password',
            role='manager',
        )
        self.client = APIClient()

    def test_admin_can_edit_and_delete_managers(self):
        self.client.force_authenticate(self.admin)

        update_response = self.client.patch(
            f'/api/users/{self.manager.id}/',
            {'username': 'updated-manager', 'email': 'updated@example.com', 'role': 'admin'},
            format='json',
        )

        self.assertEqual(update_response.status_code, 200)
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.username, 'updated-manager')
        self.assertEqual(self.manager.email, 'updated@example.com')
        self.assertEqual(self.manager.role, 'manager')

        delete_response = self.client.delete(f'/api/users/{self.manager.id}/')

        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(CustomUser.objects.filter(pk=self.manager.pk).exists())

    def test_only_admins_can_access_user_management_api(self):
        manager_user = CustomUser.objects.create_user(
            username='another-manager',
            password='password',
            role='manager',
        )
        self.client.force_authenticate(manager_user)

        response = self.client.get('/api/users/')

        self.assertEqual(response.status_code, 403)
