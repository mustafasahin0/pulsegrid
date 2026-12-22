# EscalationPolicyUpdateRequest

Partial update — only the provided fields change.  ``name`` is a NOT NULL column and ``steps`` is a required wholesale-replace collection (``min_length=1`` at creation), so an explicit ``null`` on either is a client error and is rejected here (issue #156: the null used to fall through the handler's ``is not None`` guards to a misleading 200 no-op). ``description`` maps to a nullable column and an explicit ``null`` remains the documented \"clear this\" path — it is deliberately NOT in the guard list, and a blanket reject-all-nulls here would be a silent regression.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**steps** | [**List[EscalationStepCreate]**](EscalationStepCreate.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.escalation_policy_update_request import EscalationPolicyUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationPolicyUpdateRequest from a JSON string
escalation_policy_update_request_instance = EscalationPolicyUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(EscalationPolicyUpdateRequest.to_json())

# convert the object into a dict
escalation_policy_update_request_dict = escalation_policy_update_request_instance.to_dict()
# create an instance of EscalationPolicyUpdateRequest from a dict
escalation_policy_update_request_from_dict = EscalationPolicyUpdateRequest.from_dict(escalation_policy_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


