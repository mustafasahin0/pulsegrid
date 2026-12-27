# BillingSubscriptionRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cancel_at_period_end** | **bool** |  | 
**current_period_end** | **datetime** |  | [optional] 
**grace_until** | **datetime** |  | [optional] 
**max_monitors** | **int** |  | 
**member_count** | **int** |  | 
**org_id** | **int** |  | 
**plan** | **str** |  | 
**plan_tier** | **str** |  | [optional] 
**price_id** | **str** |  | [optional] 
**quantity** | **int** |  | [optional] 
**seat_limit** | **int** |  | [optional] 
**status** | **str** |  | 
**trial_end** | **datetime** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.billing_subscription_read import BillingSubscriptionRead

# TODO update the JSON string below
json = "{}"
# create an instance of BillingSubscriptionRead from a JSON string
billing_subscription_read_instance = BillingSubscriptionRead.from_json(json)
# print the JSON string representation of the object
print(BillingSubscriptionRead.to_json())

# convert the object into a dict
billing_subscription_read_dict = billing_subscription_read_instance.to_dict()
# create an instance of BillingSubscriptionRead from a dict
billing_subscription_read_from_dict = BillingSubscriptionRead.from_dict(billing_subscription_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


