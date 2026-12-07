from django.db import migrations, models


def snapshot_account_names(apps, schema_editor):
    Transaction = apps.get_model("finance", "Transaction")
    for transaction in Transaction.objects.select_related("account", "transfer_account").iterator():
        updates = {}
        if transaction.account_id and transaction.account:
            updates["account_name"] = transaction.account.name
        if transaction.transfer_account_id and transaction.transfer_account:
            updates["transfer_account_name"] = transaction.transfer_account.name
        if updates:
            Transaction.objects.filter(pk=transaction.pk).update(**updates)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0008_alter_transaction_transaction_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="transaction",
            name="account_name",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="transaction",
            name="transfer_account_name",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.RunPython(snapshot_account_names, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="transaction",
            name="account",
            field=models.ForeignKey(blank=True, null=True, on_delete=models.SET_NULL, related_name="transactions", to="finance.account"),
        ),
        migrations.AlterField(
            model_name="transaction",
            name="transfer_account",
            field=models.ForeignKey(blank=True, null=True, on_delete=models.SET_NULL, related_name="incoming_transfers", to="finance.account"),
        ),
    ]
