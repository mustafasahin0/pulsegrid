# ServiceRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**description** | **str** |  | [optional] 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**owner_email** | **str** |  | [optional] 
**repo_url** | **str** |  | [optional] 
**slug** | **str** |  | 
**tier** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.service_read import ServiceRead

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceRead from a JSON string
service_read_instance = ServiceRead.from_json(json)
# print the JSON string representation of the object
print(ServiceRead.to_json())

# convert the object into a dict
service_read_dict = service_read_instance.to_dict()
# create an instance of ServiceRead from a dict
service_read_from_dict = ServiceRead.from_dict(service_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


