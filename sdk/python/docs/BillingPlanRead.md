# BillingPlanRead

One entry in the config-defined plan catalog (``GET /billing/plans``).  ``available`` is False when the plan's Stripe Price ID is not configured — checkout for that plan answers 503. ``seat_limit`` is always null in Phase 1 (per-seat pricing is Phase 2).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**available** | **bool** |  | 
**label** | **str** |  | 
**max_monitors** | **int** |  | 
**plan_id** | **str** |  | 
**seat_limit** | **int** |  | [optional] 
**trial_days** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.billing_plan_read import BillingPlanRead

# TODO update the JSON string below
json = "{}"
# create an instance of BillingPlanRead from a JSON string
billing_plan_read_instance = BillingPlanRead.from_json(json)
# print the JSON string representation of the object
print(BillingPlanRead.to_json())

# convert the object into a dict
billing_plan_read_dict = billing_plan_read_instance.to_dict()
# create an instance of BillingPlanRead from a dict
billing_plan_read_from_dict = BillingPlanRead.from_dict(billing_plan_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


