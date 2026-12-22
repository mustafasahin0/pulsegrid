# UsageResource

One metered resource: live count against the org's limit.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**limit** | **int** |  | 
**resource** | **str** |  | 
**used** | **int** |  | 
**utilization_pct** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.usage_resource import UsageResource

# TODO update the JSON string below
json = "{}"
# create an instance of UsageResource from a JSON string
usage_resource_instance = UsageResource.from_json(json)
# print the JSON string representation of the object
print(UsageResource.to_json())

# convert the object into a dict
usage_resource_dict = usage_resource_instance.to_dict()
# create an instance of UsageResource from a dict
usage_resource_from_dict = UsageResource.from_dict(usage_resource_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


